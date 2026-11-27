import tempfile,unittest,sqlite3
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
from sequential_lab import *
TARGET='https://chatgpt.com/c/test';B={'hwnd':1,'pid':2,'tab':'3.4'}
def good(r,b):return dict(status='STEP_UI_ACK_IDLE_OBSERVED',url=r['target'],nonce=r['nonce'],**b,stableObservations=4,idleSeconds=4.5,promptObserved=True,ackObserved=True,composerEmpty=True,invocationAttempted=True,invokeReturned=True,addressUnfocused=True,busyObserved=False,foreignRouteObserved=False,selectedCount=1)
def fake(s,r,b):
    o=good(r,b);put(s/'draft-intent.json',dict(action='PREPARE_STEP_ONCE',nonce=r['nonce'],prompt=r['prompt'],target=r['target'],**b));put(s/'send-intent.json',dict(action='SEND_STEP_ONCE',nonce=r['nonce'],prompt=r['prompt'],target=r['target'],**b));put(s/'send-returned.json',{'nonce':r['nonce']});put(s/'step-observation.json',o);return o
class Tests(unittest.TestCase):
    def test_fixture(self):self.assertEqual(len(load_txt(ROOT/'linear-test.txt')[1]),3)
    def test_other_txt_refused(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'x.txt';p.write_text('hello');self.assertRaises(ValueError,load_txt,p)
    def test_distinct_ack(self):
        r=request('x',TARGET,'a'*32);self.assertNotIn(r['ack'],r['prompt'])
    def test_reject_bad_proof(self):
        r=request('x',TARGET,'a'*32)
        for k,v in [('nonce','other'),('url','other'),('tab','other'),('busyObserved',True),('composerEmpty',False),('ackObserved',False),('promptObserved',False),('idleSeconds',3.9),('stableObservations',2),('foreignRouteObserved',True)]:
            with self.subTest(k=k):o=good(r,B);o[k]=v;self.assertRaises(ValueError,verify_observation,o,r,B)
    def test_sequence_and_no_rerun(self):
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t)/'run';raw,prompts=load_txt(ROOT/'linear-test.txt');calls=[]
            def send(s,r,b):calls.append(s.name);return fake(s,r,b)
            o=execute(stage,raw,prompts,TARGET,B,send);self.assertEqual(o['confirmedMessages'],3);self.assertEqual(calls,['001','002','003']);self.assertRaises(FileExistsError,execute,stage,raw,prompts,TARGET,B,send);self.assertEqual(len(calls),3)
    def test_timeout_stops(self):
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t)/'run';raw,prompts=load_txt(ROOT/'linear-test.txt');calls=[]
            def send(s,r,b):
                calls.append(s.name)
                if len(calls)==2:put(s/'send-intent.json',{});raise TimeoutError('uncertain')
                return fake(s,r,b)
            o=execute(stage,raw,prompts,TARGET,B,send);self.assertEqual(o['confirmedMessages'],1);self.assertEqual(o['dispatchIntents'],2);self.assertEqual(calls,['001','002']);self.assertEqual(o['status'],'CL3_RECONCILE_NO_AUTOMATIC_RETRY')
    def test_invalid_evidence_stops(self):
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t)/'run';raw,prompts=load_txt(ROOT/'linear-test.txt')
            def send(s,r,b):o=fake(s,r,b);o['busyObserved']=True;return o
            o=execute(stage,raw,prompts,TARGET,B,send);self.assertEqual(o['confirmedMessages'],0);self.assertEqual(len(o['steps']),1)
    def test_missing_intent_stops(self):
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t)/'run';raw,prompts=load_txt(ROOT/'linear-test.txt');o=execute(stage,raw,prompts,TARGET,B,lambda s,r,b:good(r,b));self.assertEqual(o['confirmedMessages'],0)
    def test_prior_not_verified(self):
        with closing(sqlite3.connect(':memory:')) as c:
            c.execute('CREATE TABLE steps(step,nonce,prompt_sha,state,evidence)');r=request('x',TARGET,'a'*32);self.assertRaises(ValueError,reserve,c,2,r)
if __name__=='__main__':unittest.main()
