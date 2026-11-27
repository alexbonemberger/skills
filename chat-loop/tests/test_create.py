import unittest,tempfile,sqlite3
from contextlib import closing
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
from create_initial import register_created,check_observation,prompt
PROJECT="https://chatgpt.com/g/g-p-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-example-test"
OLD=PROJECT+"/c/old-test"
BIND={"hwnd":1,"pid":2,"tab":"3.4"}
N='a'*32
URL=PROJECT+'/c/new-test'
def obs():return dict(status='CREATED_AND_ACK_OBSERVED',nonce=N,project=PROJECT,url=URL,**BIND,stableObservations=2,promptObserved=True,ackObserved=True,foreignRouteObserved=False,invocationAttempted=True,invokeReturned=True,addressUnfocused=True,selectedCount=1)
class Tests(unittest.TestCase):
    def test_valid(self):self.assertEqual(check_observation(obs(),N,PROJECT,OLD,BIND),URL)
    def test_wrong_project(self):
        o=obs();o['url']='https://chatgpt.com/c/new-test';self.assertRaises(ValueError,check_observation,o,N,PROJECT,OLD,BIND)
    def test_existing(self):
        o=obs();o['url']=OLD;self.assertRaises(ValueError,check_observation,o,N,PROJECT,OLD,BIND)
    def test_missing_ack(self):
        o=obs();o['ackObserved']=False;self.assertRaises(ValueError,check_observation,o,N,PROJECT,OLD,BIND)
    def test_wrong_tab(self):
        o=obs();o['tab']='other';self.assertRaises(ValueError,check_observation,o,N,PROJECT,OLD,BIND)
    def test_unstable(self):
        o=obs();o['stableObservations']=1;self.assertRaises(ValueError,check_observation,o,N,PROJECT,OLD,BIND)
    def test_nonce(self):self.assertRaises(ValueError,check_observation,obs(),'b'*32,PROJECT,OLD,BIND)
    def test_ack_distinct(self):self.assertNotIn('CL2B6_ACK_'+N,prompt(N))
    def test_register_and_no_duplicate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'registry.sqlite';r=register_created(p,obs(),N,{},PROJECT,OLD,BIND);self.assertEqual(r['registrationMode'],'automatic')
            self.assertRaises(FileExistsError,register_created,p,obs(),N,{},PROJECT,OLD,BIND)
            with closing(sqlite3.connect(p)) as db:self.assertEqual(db.execute('select count(*) from chats').fetchone(),(1,))
    def test_rejection_no_db(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'registry.sqlite';o=obs();o['foreignRouteObserved']=True;self.assertRaises(ValueError,register_created,p,o,N,{},PROJECT,OLD,BIND);self.assertFalse(p.exists())
if __name__=='__main__':unittest.main()
