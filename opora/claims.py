import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fastapi import APIRouter,Request,UploadFile
from fastapi.responses import FileResponse
from .core import *

api_claims=APIRouter()

def number(value,maximum=1000000000):
    try:
        n=Decimal(str(value))
        check(n.is_finite() and 0<=n<=maximum and n.as_tuple().exponent>=-8,'Число вне допустимого диапазона')
        return n
    except InvalidOperation:
        raise HTTPException(422,'Введите число')

def cents(value):
    v=number(value)*100
    check(v==int(v),'Допустимы только копейки')
    return int(v)

def rounded(v):
    return int(v.to_integral_value(rounding=ROUND_HALF_UP))

def encode(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True)

def latest(db,table,c):
    return row(db,f"SELECT * FROM {table} WHERE cid=? AND stage=? ORDER BY id DESC",c['id'],c['stage'])

def decision(db,calc):
    if calc:return row(db,'SELECT * FROM decisions WHERE calc=?',calc['id'])

def editable(db,c):
    d=decision(db,latest(db,'calculations',c))
    check(not d or d['verdict']!='approved','Уже утверждено. Требуется отдельный этап')

@api_claims.post('/cases')
def register(p:dict,r:Request):
    with tx(r) as db:
        u=user(db,r)
        allow(u,'intake')
        contact=field(p,'contact',120)
        description=field(p,'description')
        received=day(p.get('received'))
        start=day(p['start']) if p.get('start') else None
        end=day(p['end']) if p.get('end') else start
        check(not end or start and end>=start,'Проверьте интервал события')
        ext=field(p,'external',80)
        source='operator'
        data=[contact,' '.join(description.split()),received,start,end]
        raw=hashlib.sha256(encode(p).encode()).hexdigest()
        h=hashlib.sha256(encode(data).encode()).hexdigest()
        old=row(db,'SELECT * FROM inbound WHERE source=? AND ext=?',source,ext)
        if old:
            if old['hash']==h:return dict(id=old['cid'],duplicate=True)
            audit(db,u['login'],old['cid'],'Конфликт источника',old['raw']+' / '+raw,'Конфликт')
            db.commit()
            raise HTTPException(409,'Изменилось содержание сообщения. Дело сохранено без замены')
        cid='CL'+secrets.token_hex(4).upper()
        db.execute('''INSERT INTO cases(id,dept,event,contact,description,received,event_from,event_to,owner,created)
                    VALUES(?,?,?,?,?,?,?,?,?,?)''',(cid,u['dept'],'E-'+cid,*data,'adjuster',now()))
        db.execute('INSERT INTO inbound VALUES(?,?,?,?,?)',(source,ext,h,raw,cid))
        audit(db,u['login'],cid,'Регистрация',source+' · '+ext)
        return dict(id=cid)

def contract_mock(c,key):
    if key in ['OFFLINE','UNKNOWN','INCOMPLETE']:
        return {'OFFLINE':'Сбой сервиса','UNKNOWN':'Не найдено','INCOMPLETE':'Неполные условия'}[key]
    if key!='P-'+c['id']:return 'Не найдено'
    return dict(number=key,version='А.17/1',source='Договоры • MOCK',start='2027-01-01',end='2027-12-31',
                objects=['Помещение','Имущество'],risk='Залив',limit=90000000,used=0,
                deductible=c['deductible'] if c['deductible'] is not None else 1500000,
                type='Безусловная',beneficiary='Собственник '+c['id'])

@action('policy','adjuster')
def policy(db,u,c,p):
    check(not row(db,'SELECT 1 FROM policies WHERE cid=?',c['id']),'Снимок уже сохранён')
    key=field(p,'number',80)
    data=contract_mock(c,key)
    start=c['event_from'] or (day(p.get('date')) if p.get('date') else None)
    end=c['event_to'] or start
    if isinstance(data,dict) and not (start and data['start']<start<=end<data['end']):
        data='Уточните дату или границы покрытия'
    if isinstance(data,str):
        change(db,c,status='Уточнение')
        return dict(note=data+' · повторите запрос, окончательного решения нет')
    data.update(reason=field(p,'reason'),author=u['login'])
    db.execute('INSERT INTO policies VALUES(?,?,?,?,?)',(c['id'],key,data['version'],encode(data),now()))
    change(db,c,event_from=start,event_to=end,status='Покрытие')
    return dict(note=key+' · '+data['version'])

@action('assign','adjuster','manager')
def assign(db,u,c,p):
    editable(db,c)
    check(row(db,'SELECT 1 FROM policies WHERE cid=?',c['id']),'Нужен снимок договора')
    name=field(p,'expert')
    check(row(db,"SELECT 1 FROM users WHERE login=? AND dept=? AND active AND role='expert'",name,c['dept']),'Эксперт недоступен')
    change(db,c,expert=name,status='Осмотр')
    return dict(note=name+' · '+field(p,'reason'))

@action('act','expert')
def inspection(db,u,c,p):
    editable(db,c)
    lines=p.get('lines')
    check(isinstance(lines,list) and 1<=len(lines)<=100,'Требуются позиции')
    items=[]
    for item in lines:
        check(isinstance(item,dict),'Неверная позиция')
        qty=number(item.get('qty'),100000)
        check(qty>0,'Нужно положительное количество')
        obj=field(item,'object')
        check(obj in ('Помещение','Имущество'),'Объект вне поручения')
        items.append(dict(name=field(item,'name'),object=obj,unit=field(item,'unit'),qty=str(qty),price=cents(item.get('price'))))
    body=dict(lines=items,facts=field(p,'facts'),statement=field(p,'statement'),cause=field(p,'cause'),visit=day(p.get('visit')))
    act=db.execute('INSERT INTO inspections(cid,stage,expert,at,body) VALUES(?,?,?,?,?)',(c['id'],c['stage'],u['login'],now(),encode(body))).lastrowid
    change(db,c,expert=None,status='Акт получен')
    return dict(note=f'Акт №{act}')

@action('calculate','adjuster')
def calculate(db,u,c,p):
    editable(db,c)
    act=latest(db,'inspections',c)
    check(act and not c['expert'],'Ожидается акт')
    policy=json.loads(row(db,'SELECT body FROM policies WHERE cid=?',c['id'])[0])
    items=json.loads(act['body'])['lines']
    lines=p.get('lines')
    check(isinstance(lines,list) and len(lines)==len(items) and p.get('act')==act['id'],'Проверьте версию акта и позиции')
    gross=0
    for item,entry in zip(items,lines):
        check(isinstance(entry,dict) and isinstance(entry.get('included'),bool),'Нужно решение по каждой позиции')
        price=cents(entry.get('price'))
        wear=number(entry.get('wear',0),1)
        amount=rounded(number(item['qty'])*price*(1-wear)) if entry['included'] else 0
        item.update(included=entry['included'],reason=field(entry,'reason'),approved_price=price,wear=str(wear),amount=amount)
        gross+=amount
    # Supplemental acts contain new damage only. Deductible applies to cumulative loss.
    prev=row(db,"""SELECT coalesce(sum(gross),0) gross,coalesce(sum(total),0) total FROM calculations x
                JOIN decisions d ON d.calc=x.id WHERE x.cid=? AND x.stage<? AND verdict='approved'""",c['id'],c['stage'])
    fee=min(gross,max(0,policy['deductible']-prev['gross']))
    total=min(gross-fee,max(0,policy['limit']-policy['used']-prev['total']))
    old=latest(db,'calculations',c)
    delta=total-old['total'] if old else total
    idx=db.execute('''INSERT INTO calculations(cid,stage,act,author,at,body,gross,fee,total,delta)
                VALUES(?,?,?,?,?,?,?,?,?,?)''',(c['id'],c['stage'],act['id'],u['login'],now(),encode(items),gross,fee,total,delta)).lastrowid
    change(db,c,status='Согласование')
    return dict(id=idx,total=total,note=f'Расчёт №{idx}')

@action('return','manager')
def send_back(db,u,c,p):
    calc=latest(db,'calculations',c)
    check(calc and not decision(db,calc) and c['status']=='Согласование','Нет расчёта для возврата')
    reason=field(p,'reason')
    db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?)',(calc['id'],u['login'],now(),'returned',reason,'М1'))
    change(db,c,status='Доработка')
    return dict(note=reason)

@readers.append
def evidence(db,u,c,out):
    cid=c['id']
    out['files']=rows(db,'SELECT * FROM files WHERE cid=?'+(' AND actor=? AND stage=?' if u['role']=='expert' else ''),*([cid,u['login'],c['stage']] if u['role']=='expert' else [cid]))
    if u['role'] in ('expert','intake'):return
    snap=row(db,'SELECT * FROM policies WHERE cid=?',cid)
    out['policy']={**json.loads(snap['body']),'at':snap['at']} if snap else None
    for key,table in [('acts','inspections'),('calcs','calculations')]:
        out[key]=rows(db,f'SELECT * FROM {table} WHERE cid=? ORDER BY id',cid)
        for v in out[key]:
            v['body']=json.loads(v['body'])
            if key=='calcs':
                d=decision(db,v)
                v['decision']=dict(d) if d else None

@api_claims.post('/upload/{cid}')
def upload(cid:str,r:Request,files:list[UploadFile]):
    check(1<=len(files)<=30,'Не более 30 файлов')
    result=[]
    with tx(r) as db:
        u=user(db,r)
        c=getcase(db,u,cid)
        allow(u,'intake','expert','adjuster')
        check(c['status']!='Закрыто' or u['role']=='intake','Материал после закрытия принимает оператор')
        for f in files:
            name=Path(f.filename or '').name[:180]
            state='Повреждён или формат не поддерживается'
            if not f.size or f.size>80000000:
                state='Пустой или больше 80 МБ'
            else:
                data=f.file.read()
                ext=Path(name).suffix.lower()
                valid=(ext=='.pdf' and data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:]) or (ext=='.png' and data.startswith(b'\x89PNG') and b'IEND' in data[-16:])
                if ext=='.txt':
                    try:valid=bool(data.decode('utf8').strip()) and b'\x00' not in data
                    except UnicodeError:pass
                if valid:
                    sha=hashlib.sha256(data).hexdigest()
                    path=r.app.state.home/'files'/sha
                    if row(db,'SELECT 1 FROM files WHERE cid=? AND sha=?',cid,sha):state='Повтор'
                    else:
                        if not path.exists():path.write_bytes(data)
                        db.execute('INSERT INTO files(cid,name,sha,kind,actor,at,stage) VALUES(?,?,?,?,?,?,?)',(cid,name,sha,ext,u['login'],now(),c['stage']))
                        state='Принят'
            result.append(dict(name=name,result=state))
        audit(db,u['login'],cid,'Материалы',encode(result))
        change(db,c,rev=c['rev']+1)
    return result

@api_claims.get('/files/{fid}')
def download(fid:int,r:Request):
    with tx(r) as db:
        u=user(db,r)
        f=row(db,'SELECT * FROM files WHERE id=?',fid)
        check(f,'Нет доступа',403)
        c=getcase(db,u,f['cid'])
        check(u['role']!='expert' or f['actor']==u['login'] and f['stage']==c['stage'],'Нет доступа',403)
        path=r.app.state.home/'files'/f['sha']
        check(path.is_file(),'Хранилище недоступно',503)
        audit(db,u['login'],f['cid'],'Выдача файла',str(fid))
        return FileResponse(path,filename=f['name'],media_type='application/octet-stream')
