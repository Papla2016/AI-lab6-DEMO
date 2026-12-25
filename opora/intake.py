"""Versioned inbox of synthetic messages and a separate non-claims queue."""
import hashlib
import json
import secrets

from fastapi import APIRouter, HTTPException, Query, Request

from .claims import cents, encode
from .core import action,allow,audit,change,check,day,field,getcase,now,reader,row,rows,tx,user

intake_api=APIRouter()
SOURCES={"Оператор":"operator","Реестр":"registry"}


def log(db,u,cid,source,external,raw,normalized,body,result):
    db.execute("""INSERT INTO deliveries(cid,source,external,actor,at,raw,normalized,body,result)
               VALUES(?,?,?,?,?,?,?,?,?)""",(cid,source,external,u["login"],now(),raw,normalized,encode(body),result))


@intake_api.post("/cases")
def register(p:dict,r:Request):
    with tx(r) as db:
        u=user(db,r)
        allow(u,"intake")
        channel=p.get("source","Оператор")
        check(isinstance(channel,str) and channel in SOURCES,"Проверьте канал")
        source=SOURCES[channel]
        ext=field(p,"external",80)
        contact=field(p,"contact",120)
        description=field(p,"description")
        received=day(p.get("received"))
        start=day(p["start"]) if p.get("start") else None
        end=day(p["end"]) if p.get("end") else start
        check(not end or start and end>=start,"Проверьте интервал события")
        amount=cents(p["amount"]) if p.get("amount") not in (None,"") else None
        data=[contact," ".join(description.split()),received,start,end]
        normalized=data if amount is None else [*data,amount]
        body=dict(contact=contact,description=description,received=received,start=start,end=end,amount=amount)
        raw=hashlib.sha256(encode(p).encode()).hexdigest()
        h=hashlib.sha256(encode(normalized).encode()).hexdigest()
        old=row(db,"SELECT * FROM inbound WHERE source=? AND ext=?",source,ext)
        if old:
            cid=old["cid"]
            c=getcase(db,u,cid)
            if old["hash"]==h or row(db,"""SELECT 1 FROM deliveries WHERE cid=? AND normalized=?
                              AND (result='Принято' OR choice='Изменить')""",cid,h):
                log(db,u,cid,channel,ext,raw,h,body,"Повтор")
                audit(db,u["login"],cid,"Повтор регистрации",channel)
                return {"id":cid,"duplicate":True}
            log(db,u,cid,channel,ext,raw,h,body,"Конфликт")
            audit(db,u["login"],cid,"Конфликт источника",old["raw"]+" / "+raw,"Конфликт")
            change(db,c,rev=c["rev"]+1)
            db.commit()
            raise HTTPException(409,f"Содержание изменилось. Нужен разбор в деле {cid}")
        cid="CL"+secrets.token_hex(4).upper()
        db.execute("""INSERT INTO cases(id,dept,event,contact,description,received,event_from,event_to,owner,created)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",(cid,u["dept"],"E-"+cid,*data,"adjuster",now()))
        db.execute("INSERT INTO inbound VALUES(?,?,?,?,?)",(source,ext,h,raw,cid))
        log(db,u,cid,channel,ext,raw,h,body,"Принято")
        audit(db,u["login"],cid,"Регистрация",channel)
        return {"id":cid}


@reader
def incoming(db,u,c,out):
    if u["role"] not in ("intake","manager"):
        return
    out["deliveries"]=rows(db,"SELECT * FROM deliveries WHERE cid=? ORDER BY id",c["id"])
    for item in out["deliveries"]:
        item["body"]=json.loads(item["body"])
    out["matches"]=rows(db,"""SELECT id,description,received FROM cases WHERE dept=? AND id!=?
        AND (contact=? OR (description=? AND event_from<=? AND event_to>=?)) ORDER BY rowid DESC LIMIT 10""",
        c["dept"],c["id"],c["contact"],c["description"],c["event_to"],c["event_from"])


@action("review_delivery","manager",closed=True)
def review_delivery(db,u,c,p):
    choice=field(p,"choice")
    reason=field(p,"reason")
    check(type(p.get("id")) is int and choice in ("Изменить","Сохранить"),"Укажите действие")
    item=row(db,"""SELECT * FROM deliveries WHERE id=? AND cid=? AND result='Конфликт'
                 AND reviewed IS NULL""",p["id"],c["id"])
    check(item,"Нет открытого расхождения")
    if choice=="Изменить":
        original=row(db,"SELECT body FROM deliveries WHERE cid=? AND result='Принято'",c["id"])
        check(original and c["status"] in ("Принято","Уточнение")
              and not row(db,"SELECT 1 FROM case_contracts WHERE cid=?",c["id"]),
              "Правка допускается до фиксации договора")
        old=json.loads(original["body"])
        new=json.loads(item["body"])
        check(all(new[k]==old[k] for k in ("amount","start","end","received")),
              "Изменять можно только описание и контакт")
        change(db,c,description=" ".join(new["description"].split()),contact=new["contact"])
    db.execute("UPDATE deliveries SET reviewer=?,reviewed=?,choice=?,reason=? WHERE id=?",
               (u["login"],now(),choice,reason,item["id"]))
    return {"note":f"Сообщение №{item['id']} · {choice} · {reason}"}


@intake_api.post("/inquiries")
def inquire(p:dict,r:Request):
    with tx(r) as db:
        u=user(db,r)
        allow(u,"intake")
        text=field(p,"text",2000)
        external=field(p,"external",80)
        existing=row(db,"SELECT * FROM inquiries WHERE dept=? AND external=?",u["dept"],external)
        if existing:
            check(existing["text"]==text,"Изменилось содержание обращения",409)
            return {"id":existing["id"],"duplicate":True}
        ref="IN-"+secrets.token_hex(5).upper()
        db.execute("INSERT INTO inquiries(id,dept,external,actor,registered,text) VALUES(?,?,?,?,?,?)",
                   (ref,u["dept"],external,u["login"],now(),text))
        audit(db,u["login"],None,"Справочное обращение",ref)
        return {"id":ref}


@intake_api.get("/inquiries")
def queue(r:Request,q:str=Query("",max_length=200),page:int=Query(1,ge=1,le=100000)):
    with tx(r,False) as db:
        u=user(db,r)
        allow(u,"intake","manager")
        params=(u["dept"],q.strip().casefold())
        where=" FROM inquiries WHERE dept=? AND instr(fold(id || ' ' || text || ' ' || external),?)>0"
        return {"total":row(db,"SELECT count(*)"+where,*params)[0],
                "items":rows(db,"SELECT *"+where+" ORDER BY resolved IS NOT NULL,registered DESC,id LIMIT 10 OFFSET ?",*params,(page-1)*10)}


@intake_api.post("/inquiries/{ref}")
def answer(ref:str,p:dict,r:Request):
    with tx(r) as db:
        u=user(db,r)
        allow(u,"manager")
        check(db.execute("""UPDATE inquiries SET resolution=?,resolver=?,resolved=?
                         WHERE id=? AND dept=? AND resolved IS NULL""",
                         (field(p,"reason"),u["login"],now(),ref,u["dept"])).rowcount,
              "Открытое обращение не найдено",409)
        audit(db,u["login"],None,"Завершено справочное обращение",ref)
        return {"id":ref}
