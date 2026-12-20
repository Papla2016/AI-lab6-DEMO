import tempfile,unittest,sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from opora.app import create

class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.app=create(self.home)
        self.client=TestClient(self.app).__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
        self.cid='CL17001'

    def login(self,name):
        res=self.client.post('/api/login',json=dict(login=name,password='demo17'))
        self.assertEqual(res.status_code,200,res.text)
        self.client.headers['X-CSRF']=res.json()['csrf']

    def detail(self):
        res=self.client.get('/api/cases/'+self.cid)
        self.assertEqual(res.status_code,200,res.text)
        return res.json()

    def do(self,op,expected=200,**data):
        data.setdefault('rev',self.detail()['rev'])
        res=self.client.post('/api/cases/'+self.cid+'/'+op,json=data)
        self.assertEqual(res.status_code,expected,res.text)
        return res.json()

    def test_access(self):
        self.assertEqual(self.client.get('/api/cases').status_code,401)
        for name in ['expert','north','admin']:
            self.login(name)
            self.assertEqual(self.client.get('/api/cases').json(),[])
            self.assertEqual(self.client.get('/api/cases/'+self.cid).status_code,403)
        self.login('finance')
        token=self.client.cookies['sid']
        self.assertEqual(self.client.post('/api/users/control').status_code,403)
        self.login('admin')
        with sqlite3.connect(self.home/'base.db') as db:
            db.execute("INSERT INTO sessions VALUES('parallel','finance','x',unixepoch()+5000)")
        self.assertEqual(self.client.post('/api/users/finance').status_code,200)
        with sqlite3.connect(self.home/'base.db') as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions WHERE login='finance'").fetchone()[0],0)
        self.client.headers.pop('X-CSRF')
        self.assertEqual(self.client.post('/api/users/control').status_code,403)

    def test_restart(self):
        self.login('manager')
        self.assertEqual(self.detail()['sample'],26000000)
        with sqlite3.connect(self.home/'base.db') as db:
            db.execute("INSERT INTO cases(id,dept) VALUES('OTHER','Север')")
        with TestClient(create(self.home)) as client:
            client.cookies.update(self.client.cookies)
            self.assertEqual(len(client.get('/api/cases').json()),4)
        with sqlite3.connect(self.home/'base.db') as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM cases').fetchone()[0],5)

    def act(self,amount=260000):
        self.login(getattr(self,'owner','adjuster'))
        if not self.detail()['policy']:
            self.do('policy',number='P-'+self.cid,reason='Залив подтверждён',date='2027-03-14')
        self.do('assign',expert='expert',reason='Осмотр')
        self.login('expert')
        self.assertNotIn('contact',self.detail())
        self.assertNotIn('policy',self.detail())
        lines=[dict(name=n,object=obj,price=v,qty=1,unit='шт') for n,obj,v in [
            ('Потолок','Помещение',amount-1000),('Шкаф','Имущество',1000),('Обогреватель','Имущество',500)]]
        self.do('act',lines=lines,facts='Следы',statement='Залив',cause='Вода',visit='2027-03-16')
        self.assertEqual(self.client.get('/api/cases/'+self.cid).status_code,403)
        self.login(getattr(self,'owner','adjuster'))
        self.lines=[dict(included=i<2,price=v['price'],reason='покрыт' if i<2 else 'исключение') for i,v in enumerate(lines)]
        self.act_id=self.detail()['acts'][-1]['id']

    def calc(self):
        return self.do('calculate',act=self.act_id,lines=self.lines)

    def test_intake(self):
        self.login('intake')
        data=dict(external='7',description='Залив дома',contact='a@example.invalid',received='2027-03-15')
        def submit():return self.client.post('/api/cases',json=data)
        self.cid=submit().json()['id']
        data.update(description='Залив  дома')
        self.assertTrue(submit().json()['duplicate'])
        data.update(description='Другое')
        self.assertEqual(submit().status_code,409)
        self.assertIsNone(self.detail()['event_from'])
        self.login(getattr(self,'owner','adjuster'))
        self.do('policy',number='OFFLINE')
        self.assertIsNone(self.detail()['policy'])
        self.act()
        self.assertEqual(self.calc()['total'],24500000)

    def test_revision(self):
        self.act()
        self.lines[0]['price']-=10000
        self.assertEqual(self.calc()['total'],23500000)
        self.login('manager')
        self.do('return',reason='Уточнить отделку')
        self.login(getattr(self,'owner','adjuster'))
        self.lines[0]['price']+=10000
        self.assertEqual(self.calc()['total'],24500000)
        a,b=self.detail()['calcs']
        self.assertEqual(a['decision']['comment'],'Уточнить отделку')
        self.assertEqual(b['delta'],1000000)
        self.assertEqual(b['body'][2]['amount'],0)

    def test_files(self):
        self.login('intake')
        def upload(nums):
            return self.client.post('/api/upload/'+self.cid,files=[('files',('act.txt',v)) for v in nums]).json()
        upload([b'a',b'b'])
        results=upload([b'a',b'b',b'\xff']+[str(i).encode() for i in range(7)])
        self.assertEqual([x['result'] for x in results].count('Принят'),7)
        self.assertEqual(len(self.detail()['files']),9)

    def approved(self,amount=260000,share='1'):
        self.act(amount)
        self.calc()
        self.do('approve',403,reason='Сам')
        self.login('manager')
        self.do('approve',reason='Согласовано')
        self.login('finance')
        parts=[dict(share=share,recipient='А',basis='Собственник')]
        if share!='1':parts.append(dict(share='0.5',recipient='Б',basis='Подрядчик'))
        self.do('allocate',parts=parts)
        self.aid=str(self.detail()['allocations'][0]['id'])

    def issue(self,amount,aid=None):
        return self.do('order',allocation=aid or self.aid,amount=amount,account='TEST-A')['id']

    def send(self,oid):
        self.login('checker')
        self.do('verify',id=oid)
        self.login('finance')
        return self.do('send',id=oid)['key']

    def pay(self,oid,amount,result='Проведено',version='1',**options):
        p=dict(id=oid,amount=amount,result=result,reference='B'+str(oid),currency='RUB',version=version,effective='2027-03-19',reason='Счёт закрыт')
        p.update(options)
        return self.do('bank',**p)

    def test_split(self):
        self.approved()
        x=self.issue(70000)
        self.do('verify',403,id=x)
        self.assertEqual(self.send(x),self.do('send',id=x)['key'])
        self.pay(x,70000)
        self.assertTrue(self.pay(x,70000)['duplicate'])
        y=self.issue(175000)
        self.send(y)
        self.pay(y,175000)
        self.assertEqual(len(self.detail()['ledger']),3)
        self.login(getattr(self,'owner','adjuster'))
        self.do('close',reason='Завершено')
        self.assertEqual(self.detail()['closings'][0]['paid'],24500000)
        self.do('reserve',422,component='Юрист',amount=100,reason='Правка')

    def test_reserve(self):
        self.approved()
        self.do('reserve',amount=180000,component='Возмещение',reason='Пересмотр')
        x=self.issue(70000)
        y=self.issue(20000)
        self.send(x)
        self.send(y)
        self.pay(x,70000)
        self.pay(y,20000,'Отказ')
        self.pay(x,70000)
        self.do('transfer',422,source='Возмещение',target='Юрист',amount=110001,reason='Тест')
        self.assertEqual(self.detail()['balances'][0]['value'],11000000)
        self.assertEqual(len(self.detail()['ledger']),3)
        self.assertTrue(self.pay(x,71000)['conflict'])
        self.assertTrue(self.detail()['tasks'])

    def test_replacement(self):
        self.approved(260000,'0.5')
        x=self.issue(122500)
        y=self.issue(122500,str(self.detail()['allocations'][1]['id']))
        self.send(x)
        self.send(y)
        self.pay(x,122500)
        self.pay(y,122500,'Отказ')
        z=self.do('replace',id=y,account='TEST-B',reason='Новый счёт')['id']
        self.do('send',422,id=z)
        self.do('verify',403,id=z)
        self.send(z)
        self.pay(z,122500,version='2')
        self.pay(x,122500)
        self.assertEqual([o['state'] for o in self.detail()['orders']],['Проведено','Заменено','Проведено'])
        self.assertEqual(self.detail()['balances'][0]['value'],0)

    def test_change_before_send(self):
        self.approved(260000,'0.5')
        x=self.issue(122500)
        y=self.issue(122500,str(self.detail()['allocations'][1]['id']))
        self.login('checker')
        for oid in (x,y):self.do('verify',id=oid)
        self.login('finance')
        z=self.do('replace',id=y,account='TEST-2',reason='Смена')['id']
        self.do('send',422,id=y)
        self.do('send',422,id=z)
        self.do('send',id=x)
        self.send(z)
        self.assertTrue(self.pay(z,122500,version='2',currency='USD')['conflict'])
        self.assertEqual(self.detail()['balances'][0]['value'],24500000)

    def test_bill_reopen(self):
        self.cid='CL17003'
        self.approved(80000)
        oid=self.issue(80000)
        self.send(oid)
        self.pay(oid,80000)
        self.do('bill',other='CL17002',amount='12000',ref='INV1')
        self.login('adjuster')
        self.do('close',422,reason='Рано')
        self.login('manager')
        oid=self.do('split_bill',id=1,first=7000,rule='По часам')['id']
        self.send(oid)
        self.pay(oid,12000)
        self.assertEqual(self.detail()['ledger'][-1]['amount'],-700000)
        self.cid='CL17002'
        self.assertEqual(self.detail()['ledger'][-1]['amount'],-500000)
        self.cid='CL17003'
        self.login('adjuster')
        self.do('close',reason='Выполнено')
        self.do('letter',address='client3@example.invalid',confirm=True)
        self.login('intake')
        self.client.post('/api/upload/'+self.cid,files={'files':('скрытое.txt',b'evidence')})
        self.login('manager')
        params=dict(reason='Скрытый ущерб',file='1',representative='А',expires='2035-01-01')
        self.do('reopen',422,reviewer='adjuster',**params)
        self.do('reopen',reviewer='reviewer',**params)
        self.owner='reviewer'
        self.approved(9000)
        self.assertEqual(self.detail()['calcs'][-1]['total'],900000)
        self.assertEqual(len(self.detail()['orders']),2)
        oid=self.issue(9000)
        self.send(oid)
        self.pay(oid,9000)
        self.assertEqual(self.detail()['balances'][0]['value'],0)

    def test_receipt_report(self):
        self.approved()
        x=self.issue(70000)
        self.send(x)
        self.pay(x,70000,effective='2020-05-01')
        self.login('lawyer')
        self.do('recovery',id=x,debtor='Тест',basis='Акт',amount=50000)
        self.do('recovery',422,id=x,debtor='Тест',basis='Повтор',amount=50000)
        self.login('finance')
        self.do('receipt',ref='R-1',amount=9000,effective='2020-05-07')
        self.do('apply_receipt',id=1,recovery='1')
        old,new=[self.do('report',cutoff='2020-06-01',mode=m) for m in ['Известно тогда','Пересчитано']]
        self.assertEqual(old['totals']['Поступило'],0)
        self.assertEqual(new['totals']['Распределено'],900000)
        self.assertEqual(new['totals']['Оплачено'],7000000)
        self.assertTrue(new['late'])
        self.assertEqual(self.detail()['reports'][0]['body'],old)

    def test_snapshot(self):
        import io,zipfile,json
        from opora.archive import backup,restore
        self.login('intake')
        self.client.post('/api/upload/'+self.cid,files={'files':('act.txt',b'evidence')})
        self.approved()
        x=self.issue(70000)
        self.send(x)
        self.pay(x,70000)
        y=self.issue(50000)
        self.send(y)
        self.login('control')
        archive=self.client.get('/api/archive/'+self.cid)
        with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
            m=json.loads(z.read('manifest.json'))
            self.assertNotIn('account',m['orders'][0])
            self.assertEqual(z.read('files/'+m['files'][0]['sha']),b'evidence')
        with tempfile.TemporaryDirectory() as d:
            src,dst=Path(d)/'snapshot',Path(d)/'restored'
            backup(self.home,src)
            self.assertEqual(restore(src,dst)['pending'],[y])
            with TestClient(create(dst)) as app:
                app.cookies.update(self.client.cookies)
                self.assertEqual(app.get('/api/me').status_code,401)
                app.post('/api/login',json=dict(login='manager',password='demo17'))
                copy=app.get('/api/cases/'+self.cid).json()
                for key in ['ledger','calcs','orders','files','balances']:
                    self.assertEqual(copy[key],m[key])
            (src/'files'/m['files'][0]['sha']).write_bytes(b'changed')
            with self.assertRaises(ValueError):restore(src,Path(d)/'bad')
