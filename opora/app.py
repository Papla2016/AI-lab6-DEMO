import secrets
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .core import *

def create(home):
    @asynccontextmanager
    async def lifespan(app):
        init(app.state.home)
        yield
    instance=FastAPI(title='Опора дома',lifespan=lifespan)
    instance.state.home=Path(home)
    instance.include_router(api)
    instance.mount('/',StaticFiles(directory=ROOT.parent/'static',html=True))
    return instance

from fastapi import APIRouter
api=APIRouter(prefix='/api')
from .claims import api_claims
from . import finance
from . import review
from .archive import api_archive
api.include_router(api_archive)
api.include_router(api_claims)

class Login(BaseModel):
    login:str=Field(max_length=32)
    password:str=Field(max_length=200)

@api.post('/login')
def login(p:Login,r:Request,response:Response):
    with tx(r) as db:
        a=row(db,'SELECT * FROM users WHERE login=? AND active=1',p.login)
        check(a and secrets.compare_digest(a['digest'],digest(p.password,a['salt'])),'Проверьте логин и пароль',401)
        sid=secrets.token_urlsafe()
        csrf=secrets.token_urlsafe()
        db.execute('DELETE FROM sessions WHERE token=? OR expires<=unixepoch()',(r.cookies.get('sid',''),))
        db.execute('INSERT INTO sessions VALUES(?,?,?,unixepoch()+28800)',(sid,p.login,csrf))
        audit(db,p.login,None,'Вход')
        response.set_cookie('sid',sid,httponly=True,samesite='strict',secure=r.url.scheme=='https')
        return dict(csrf=csrf,role=a['role'])

@api.post('/logout')
def logout(r:Request,response:Response):
    with tx(r) as db:
        user(db,r)
        db.execute('DELETE FROM sessions WHERE token=?',(r.cookies.get('sid'),))
        response.delete_cookie('sid')

@api.get('/me')
def me(r:Request):
    with tx(r,False) as db:
        u=user(db,r)
        return {**u,'roles':ROLES,'users':rows(db,'SELECT login,role,active FROM users') if u['role']=='admin' else []}

@api.post('/users/{login}')
def toggle(login:str,r:Request):
    with tx(r) as db:
        u=user(db,r)
        allow(u,'admin')
        check(login in USERS and login!='admin','Недопустимый пользователь')
        db.execute('UPDATE users SET active=1-active WHERE login=?',(login,))
        db.execute('DELETE FROM sessions WHERE login=?',(login,))
        audit(db,u['login'],None,'Изменение доступа',login)

@api.get('/cases')
def queue(r:Request,q:str=''):
    with tx(r,False) as db:
        u=user(db,r)
        if u['role']=='admin':return []
        cases=rows(db,"SELECT * FROM cases WHERE dept=? AND (?!='expert' OR expert=?) ORDER BY rowid DESC",u['dept'],u['role'],u['login'])
        return [v for c in cases if q.casefold() in str(v:=summary(c,u)).casefold()]

@api.get('/cases/{cid}')
def detail(cid:str,r:Request):
    with tx(r) as db:
        u=user(db,r)
        c=getcase(db,u,cid)
        out=summary(c,u)
        for reader in readers:reader(db,u,c,out)
        if u['role'] not in ('expert','intake'):
            out['audit']=rows(db,'SELECT * FROM audit WHERE cid=? ORDER BY seq DESC',cid)
            out['tasks']=rows(db,'SELECT * FROM tasks WHERE cid=? ORDER BY id DESC',cid)
        return out

@api.post('/cases/{cid}/{op}')
def command(cid:str,op:str,p:dict,r:Request):
    actor=None
    try:
        with tx(r) as db:
            u=user(db,r)
            actor=u['login']
            c=getcase(db,u,cid)
            check(op in actions,'Неизвестная операция',404)
            fn,roles,closed=actions[op]
            allow(u,*roles)
            if u['role']=='adjuster':
                check(c['owner']==actor,'Дело назначено другому урегулировщику',403)
            check(closed or c['status']!='Закрыто','Нужен пересмотр дела')
            check(c['rev']==p.get('rev'),'Дело изменилось. Обновите карточку',409)
            result=fn(db,u,c,p) or {}
            db.execute('UPDATE cases SET rev=rev+1 WHERE id=?',(cid,))
            audit(db,actor,cid,op,result.get('note',''))
            return result
    except HTTPException as e:
        if actor and op in actions:
            with tx(r) as db:audit(db,actor,cid,op,str(e.detail),'Отказ')
        raise

app=create(os.getenv('OPORA_HOME','var'))
