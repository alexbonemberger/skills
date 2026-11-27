"""CL3 bounded laboratory primitives; not a standalone production dispatcher."""
import hashlib,json,os,sqlite3,subprocess,sys,time,uuid,re
from pathlib import Path
from contextlib import closing
from validate import parse_txt,conversation,require,MAX_BYTES
from registry import select
from create_initial import digest,canonical,sha,read,put
ROOT=Path(__file__).resolve().parent
def load_txt(path):
    require(path.suffix.lower()=='.txt','TXT_REQUIRED')
    with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
    require(len(raw)<=MAX_BYTES,'TXT_TOO_LARGE');text=raw.decode('utf-8-sig');parse_txt(text)
    prompts=[s.strip() for s in re.split(r'^---PROMPT---[ \t]*\r?$',text,flags=re.M)]
    # This increment is a bounded lab, not a general dispatch grant.
    require(prompts==[f'Teste isolado Chat-Loop CL3, etapa {i} de 3. Sem ferramentas ou outras acoes.' for i in range(1,4)],'LAB_FIXTURE_ONLY')
    return raw,prompts

def request(text,target,nonce):
    return {'target':target,'nonce':nonce,'prompt':text+' Responda somente concatenando CL3_ACK_ e '+nonce+'.','ack':'CL3_ACK_'+nonce}

def verify_observation(o,r,b):
    require(o.get('status')=='STEP_UI_ACK_IDLE_OBSERVED','STEP_NOT_CONFIRMED')
    require(o.get('url')==r['target'] and o.get('nonce')==r['nonce'] and all(o.get(k)==v for k,v in b.items()),'BINDING_OR_NONCE_DRIFT')
    require(all(o.get(k) is True for k in ('promptObserved','ackObserved','composerEmpty','invocationAttempted','invokeReturned','addressUnfocused')),'MISSING_UI_PROOF')
    require(o.get('busyObserved') is False and o.get('foreignRouteObserved') is False,'BUSY_OR_FOREIGN')
    require(type(o.get('stableObservations')) is int and o['stableObservations']>=3 and type(o.get('idleSeconds')) in (int,float) and 4<=o['idleSeconds']<=180 and o.get('selectedCount')==1,'IDLE_NOT_STABLE')

def worker(name,args,timeout):
    w=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    p=subprocess.run([str(w),'-NoLogo','-NoProfile','-NonInteractive','-STA','-ExecutionPolicy','RemoteSigned','-File',str(ROOT/name),*args],capture_output=True,timeout=timeout)
    require(p.returncode==0,'WORKER_EXIT_'+str(p.returncode));return json.loads(p.stdout.decode('utf-8-sig'))

def reserve(db,i,r):
    with db:
        require(db.execute('SELECT count(*) FROM steps WHERE state=\'VERIFIED\'').fetchone()[0]==i-1,'PRIOR_STEP_NOT_VERIFIED')
        require(db.execute('SELECT count(*) FROM steps').fetchone()[0]==i-1,'UNRESOLVED_RESERVATION')
        db.execute('INSERT INTO steps VALUES(?,?,?,\'RESERVED\',NULL)',(i,r['nonce'],sha(r['prompt'])))

def commit_verified(db,i,o,pins):
    with db:
        require(db.execute('UPDATE steps SET state=\'VERIFIED\',evidence=? WHERE step=? AND state=\'RESERVED\'',(canonical({'observation':o,'pins':pins}),i)).rowcount==1,'RESERVATION_MISSING')

def execute(stage,raw,prompts,target,b,dispatch,check=lambda:None):
    """Single writer, no second invocation after uncertain effect. Stage must be new."""
    stage.mkdir(parents=True,exist_ok=False)
    with (stage/'input.txt').open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    put(stage/'campaign.json',{'target':target,'binding':b,'inputSha256':hashlib.sha256(raw).hexdigest(),'maxMessages':3,'maxDurationSeconds':600})
    report={'status':'CL3_RECONCILE_NO_AUTOMATIC_RETRY','confirmedMessages':0,'dispatchIntents':0,'newChats':0,'mainAltoModified':False,'published':False,'evidenceRoot':str(stage),'steps':[],'next':'INSPECT_ONLY'}
    start=time.monotonic()
    with closing(sqlite3.connect(stage/'flow.sqlite',timeout=3)) as db:
        db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=EXTRA')
        db.execute("CREATE TABLE steps(step INTEGER PRIMARY KEY,nonce TEXT UNIQUE NOT NULL,prompt_sha TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('RESERVED','VERIFIED')),evidence TEXT)");db.commit()
        try:
            for i,text in enumerate(prompts,1):
                require(time.monotonic()-start<440,'CAMPAIGN_DEADLINE');check()
                s=stage/f'{i:03d}';s.mkdir();r=request(text,target,uuid.uuid4().hex);put(s/'request.json',r);reserve(db,i,r)
                info={'step':i,'state':'RESERVED','nonce':r['nonce']};report['steps'].append(info)
                try:o=dispatch(s,r,b)
                finally:report['dispatchIntents']+=int((s/'send-intent.json').is_file())
                put(s/'worker-result.json',o);info['observation']=o;verify_observation(o,r,b)
                require(read(s/'request.json')==r,'REQUEST_DRIFT')
                draft=read(s/'draft-intent.json');require(draft.get('action')=='PREPARE_STEP_ONCE' and draft.get('nonce')==r['nonce'] and draft.get('prompt')==r['prompt'] and draft.get('target')==target and all(draft.get(k)==v for k,v in b.items()),'DRAFT_INTENT_DRIFT')
                intent=read(s/'send-intent.json')
                require(intent.get('action')=='SEND_STEP_ONCE' and intent.get('nonce')==r['nonce'] and intent.get('prompt')==r['prompt'] and intent.get('target')==target and all(intent.get(k)==v for k,v in b.items()),'INTENT_DRIFT')
                require(read(s/'send-returned.json').get('nonce')==r['nonce'] and read(s/'step-observation.json')==o,'WORKER_EVIDENCE_DRIFT')
                pins={f:digest(s/f) for f in ('request.json','draft-intent.json','send-intent.json','send-returned.json','step-observation.json','worker-result.json')}
                check();commit_verified(db,i,o,pins);info['state']='VERIFIED';info['evidenceFiles']=pins;report['confirmedMessages']+=1
            require(db.execute('SELECT state FROM steps ORDER BY step').fetchall()==[('VERIFIED',)]*3,'INCOMPLETE_FLOW')
            report.update(status='CL3_THREE_SEQUENTIAL_ACKS_NATIVE',next='REVIEW_AND_PUBLISH_CL3')
        except Exception as e:report.update(reason=str(e),errorType=type(e).__name__)
        report['quickCheck']=db.execute('PRAGMA quick_check').fetchone()[0]
        if report['quickCheck']!='ok':report.update(status='CL3_RECONCILE_NO_AUTOMATIC_RETRY',next='INSPECT_ONLY',reason='FLOW_DB_INTEGRITY')
    report['databaseSha256']=digest(stage/'flow.sqlite');report['durationSeconds']=round(time.monotonic()-start,3)
    try:check();report['priorEvidencePreserved']=True
    except Exception as e:report.update(status='CL3_RECONCILE_NO_AUTOMATIC_RETRY',next='INSPECT_ONLY',priorEvidencePreserved=False,postcheckError=str(e))
    put(stage/'report.json',report);return report

