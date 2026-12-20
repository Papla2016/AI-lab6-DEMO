from .core import *
from .claims import cents,number,rounded,latest,decision,encode

COMPONENTS=('Возмещение','Эксперт','Юрист')
MAIN=COMPONENTS[0]

def balance(db,c,component):
    v=row(db,'SELECT value FROM balances WHERE cid=? AND component=?',c['id'],component)
    return v[0] if v else None

def movement(db,u,c,component,kind,amount,reason,operation=None,effective=None):
    before=balance(db,c,component)
    after=(before or 0)+amount
    check(after>=0,f'{component}. Остаток {(before or 0)/100:.2f} ₽, запрошено {-amount/100:.2f} ₽')
    db.execute('INSERT OR REPLACE INTO balances VALUES(?,?,?)',(c['id'],component,after))
    db.execute('''INSERT INTO ledger(cid,stage,component,kind,amount,before,after,actor,reason,effective,registered,operation)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',(c['id'],c['stage'],component,kind,amount,before,after,u['login'],reason,effective or now()[:10],now(),operation))

@action('reserve','adjuster','finance')
def reserve(db,u,c,p):
    comp=field(p,'component')
    check(comp in COMPONENTS,'Выберите компонент')
    target=cents(p.get('amount'))
    reason=field(p,'reason')
    movement(db,u,c,comp,'Оценка',target-(balance(db,c,comp) or 0),reason)
    return dict(note=comp+' · '+reason)

@action('transfer','finance')
def transfer(db,u,c,p):
    a,b=field(p,'source'),field(p,'target')
    check(a in COMPONENTS and b in COMPONENTS and a!=b,'Выберите разные компоненты')
    reason=field(p,'reason')
    amount=cents(p.get('amount'))
    check(amount>0,'Нужна положительная сумма')
    key=secrets.token_hex(12)
    for comp,x in ((a,-amount),(b,amount)):
        movement(db,u,c,comp,'Перенос',x,reason,key)

@action('approve','manager')
def approve(db,u,c,p):
    calc=latest(db,'calculations',c)
    check(calc and c['status']=='Согласование' and not decision(db,calc),'Ожидается расчёт')
    check(calc['author']!=u['login'],'Автору запрещено согласование',403)
    total=calc['total']
    previous=row(db,'''SELECT coalesce(sum(x.total),0) FROM calculations x JOIN decisions d ON d.calc=x.id
                     JOIN cases c ON c.id=x.cid WHERE c.event=? AND verdict='approved' ''',c['event'])[0]
    check(previous+total<=200000000,'Превышен учебный лимит руководителя на событие')
    reason=field(p,'reason')
    db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?)',(calc['id'],u['login'],now(),'approved',reason,f'М1 · сумма события {previous+total} коп.'))
    movement(db,u,c,MAIN,'Утверждение',total-(balance(db,c,MAIN) or 0),reason)
    change(db,c,status='Утверждено')
    return dict(note=f'Расчёт №{calc["id"]} · '+reason)

def approved(db,c):
    calc=latest(db,'calculations',c)
    d=decision(db,calc)
    check(d and d['verdict']=='approved','Нет утверждённого расчёта')
    return calc

@action('allocate','finance')
def allocate(db,u,c,p):
    calc=approved(db,c)
    check(not row(db,'SELECT 1 FROM allocations WHERE calc=?',calc['id']),'Уже распределено')
    parts=p.get('parts')
    check(isinstance(parts,list) and 1<=len(parts)<=10,'Нужны получатели')
    shares=[]
    for part in parts:
        check(isinstance(part,dict),'Неверная доля')
        shares.append(number(part.get('share'),1))
    check(sum(shares)==1 and min(shares)>0,'Подтвердите ровно 100% обязательства')
    amounts=[rounded(s*calc['total']) for s in shares]
    diff=calc['total']-sum(amounts)
    check(not diff or p.get('confirm') is True,f'Подтвердите остаток последнему получателю {diff} коп.')
    amounts[-1]+=diff
    names=set()
    for part,amt,share in zip(parts,amounts,shares):
        name=field(part,'recipient',100)
        check(name not in names and amt>0,'Нужны разные получатели с положительной суммой')
        names.add(name)
        db.execute('INSERT INTO allocations(calc,recipient,basis,share,amount,actor) VALUES(?,?,?,?,?,?)',(calc['id'],name,field(part,'basis'),str(share),amt,u['login']))
    return dict(amounts=amounts,note=f'Остаток последней доле {diff} коп.')

def find_order(db,c,p):
    check(type(p.get('id'))==int,'Нужен номер распоряжения')
    o=row(db,'SELECT * FROM orders WHERE id=? AND cid=? AND stage=?',p['id'],c['id'],c['stage'])
    check(o,'Распоряжение недоступно')
    return o

def issue(db,u,c,amt,recipient,account,aid,component=MAIN,prev=None,reason='По утверждённому расчёту'):
    check(account.startswith('TEST-') and len(account)<=50,'Нужна учебная ссылка TEST-…')
    oid=db.execute('''INSERT INTO orders(cid,stage,allocation,component,amount,recipient,account,creator,previous,version,state,op,reason,at)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(c['id'],c['stage'],aid,component,amt,recipient,account,u['login'],prev['id'] if prev else None,
                      prev['version']+1 if prev else 1,'Проверка',secrets.token_hex(12),reason,now())).lastrowid
    return dict(id=oid,note=f'Распоряжение №{oid}')

@action('order','finance')
def order(db,u,c,p):
    a=row(db,'SELECT * FROM allocations WHERE id=? AND calc=?',field(p,'allocation'),approved(db,c)['id'])
    check(a,'Выберите подтверждённую долю')
    used=row(db,"SELECT coalesce(sum(amount),0) FROM orders WHERE allocation=? AND state NOT IN ('Заменено','Отказ')",a['id'])[0]
    check(not row(db,"SELECT 1 FROM orders WHERE allocation=? AND state='Отказ'",a['id']),'Замените отклонённое распоряжение')
    amt=cents(p.get('amount'))
    check(0<amt<=a['amount']-used,'Превышен доступный остаток доли или неверная сумма')
    return issue(db,u,c,amt,a['recipient'],field(p,'account'),a['id'])

@action('replace','finance')
def replace(db,u,c,p):
    o=find_order(db,c,p)
    check(o['state'] in ('Проверка','Готово','Отказ') and o['allocation'],'Замена недоступна')
    account=field(p,'account')
    check(o['account']!=account,'Укажите новые реквизиты')
    db.execute("UPDATE orders SET state='Заменено' WHERE id=?",(o['id'],))
    return issue(db,u,c,o['amount'],o['recipient'],account,o['allocation'],prev=o,reason=field(p,'reason'))

@action('verify','finance')
def verify(db,u,c,p):
    o=find_order(db,c,p)
    check(o['state']=='Проверка','Не требуется проверка')
    check(o['creator']!=u['login'],'Нужен независимый финансовый специалист',403)
    db.execute("UPDATE orders SET state='Готово',verifier=? WHERE id=?",(u['login'],o['id']))
    return dict(note='№'+str(o['id']))

@action('send','finance')
def send(db,u,c,p):
    o=find_order(db,c,p)
    check(o['state'] in ('Готово','Отправлено'),'Отправка недоступна')
    db.execute("UPDATE orders SET state='Отправлено',sent=coalesce(sent,?) WHERE id=?",(now(),o['id']))
    change(db,c,status='Оплата')
    return dict(key=o['op'],note='MOCK · '+o['op'])

def dispute(db,c,oid,reason):
    title=f'Распоряжение №{oid} · '+reason
    if not row(db,'SELECT 1 FROM tasks WHERE cid=? AND title=? AND resolution IS NULL',c['id'],title):
        db.execute("INSERT INTO tasks(cid,title,assignee,created) VALUES(?,?,'finance',?)",(c['id'],title,now()))
    return dict(note=title,conflict=True)

@action('resolve','finance')
def resolve(db,u,c,p):
    check(type(p.get('id'))==int,'Номер задачи')
    check(db.execute("UPDATE tasks SET resolution=? WHERE id=? AND cid=? AND assignee='finance' AND resolution IS NULL",(field(p,'reason'),p['id'],c['id'])).rowcount,'Нет открытой задачи')
    return dict(note=field(p,'reason'))

@action('bank','finance',closed=True)
def bank(db,u,c,p):
    o=find_order(db,c,p)
    ref=field(p,'reference',80)
    state=field(p,'result')
    check(state in ('Проведено','Отказ'),'Неизвестный ответ')
    amount=cents(p.get('amount'))
    currency=field(p,'currency')
    version=field(p,'version')
    effective=day(p.get('effective'))
    reason=field(p,'reason') if state=='Отказ' else ''
    body=encode([o['id'],version,amount,currency,state,effective,reason])
    prev=row(db,'SELECT * FROM messages WHERE reference=?',ref)
    if prev and prev['payload']==body:
        return dict(duplicate=True,note='Повтор · '+prev['result'])
    valid=amount==o['amount'] and currency=='RUB' and version==str(o['version'])
    if prev or not valid or o['state']!='Отправлено':
        result='Противоречие или несовпадение данных'
        db.execute('INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)',(None if prev else ref,o['id'],body,result+' · '+ref,now()))
        return dispute(db,c,o['id'],result)
    if state=='Проведено':
        movement(db,u,c,o['component'],'Оплата',-amount,ref,o['op'],effective)
    db.execute('INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)',(ref,o['id'],body,state,now()))
    db.execute('UPDATE orders SET state=?,paid=? WHERE id=?',(state,effective if state=='Проведено' else None,o['id']))
    return dict(note=f"MOCK · №{o['id']} · {state} {reason}")

@action('close','adjuster')
def close(db,u,c,p):
    calc=approved(db,c)
    cid=c['id']
    check(not c['expert'] and not row(db,'SELECT 1 FROM tasks WHERE cid=? AND resolution IS NULL',cid),'Остались открытые задачи')
    check(not row(db,"SELECT 1 FROM orders WHERE cid=? AND state NOT IN ('Проведено','Заменено')",cid),'Не все распоряжения исполнены')
    check(not row(db,'SELECT 1 FROM balances WHERE cid=? AND value>0',cid),'Остался резерв')
    paid=row(db,"SELECT coalesce(sum(amount),0) FROM orders WHERE cid=? AND stage=? AND component=? AND state='Проведено'",cid,c['stage'],MAIN)[0]
    check(paid==calc['total'],'Не погашено обязательство')
    db.execute('INSERT INTO closings VALUES(?,?,?,?,?,?)',(cid,c['stage'],now(),u['login'],field(p,'reason'),paid))
    change(db,c,status='Закрыто')

@readers.append
def financial(db,u,c,out):
    if u['role'] in ('expert','intake'):return
    cid=c['id']
    for table in ('balances','ledger','orders','closings'):
        out[table]=rows(db,f'SELECT * FROM {table} WHERE cid=? ORDER BY rowid',cid)
    out['allocations']=rows(db,'SELECT * FROM allocations WHERE calc IN (SELECT id FROM calculations WHERE cid=? AND stage=?)',cid,c['stage'])
    out['messages']=rows(db,'SELECT * FROM messages WHERE oid IN (SELECT id FROM orders WHERE cid=?)',cid)
    if u['role']!='finance':
        for o in out['orders']:
            del o['account']
            del o['op']
    elif out['orders']:audit(db,u['login'],cid,'Просмотр учебных реквизитов')
