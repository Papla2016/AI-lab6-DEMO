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
