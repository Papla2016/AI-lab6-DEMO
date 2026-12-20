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
        self.login('adjuster')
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
        self.login('adjuster')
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
        self.login('adjuster')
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
        self.login('adjuster')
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
