import hashlib,json,os
from pathlib import Path
import sqlite3, time, uuid, re
from contextlib import closing
from validate import conversation
def require(ok,reason):
    if not ok:raise ValueError(reason)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'))
def sha(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def read(p):return json.loads(p.read_bytes().decode('utf-8-sig'))
def put(p,x):
    with p.open('xb') as f:f.write(canonical(x).encode());f.flush();os.fsync(f.fileno())
def prompt(n):return 'Teste isolado Chat-Loop CL2B6. Sem ferramentas ou outras acoes. Responda somente concatenando CL2B6_ACK_ e '+n+'.'
def check_observation(o,n,project,old,bind):
    require(conversation(old).startswith(project+'/c/') and re.fullmatch(r'https://chatgpt\.com/g/g-p-[0-9a-f]{32}(?:-[A-Za-z0-9][A-Za-z0-9_-]{0,127})?',project),'INVALID_PROJECT_BINDING')
    require(set(bind)=={'hwnd','pid','tab'} and all(type(bind[k]) is int and bind[k]>0 for k in ('hwnd','pid')) and isinstance(bind['tab'],str) and bool(bind['tab']),'INVALID_BINDING')
    require(o.get('status')=='CREATED_AND_ACK_OBSERVED','CREATION_NOT_VERIFIED')
    require(o.get('nonce')==n and o.get('project')==project,'NONCE_OR_PROJECT_DRIFT')
    require(all(o.get(k)==v for k,v in bind.items()),'BINDING_DRIFT')
    require(all(o.get(k) is True for k in ('promptObserved','ackObserved','invocationAttempted','invokeReturned','addressUnfocused')),'MISSING_CREATION_PROOF')
    require(o.get('foreignRouteObserved') is False and type(o.get('stableObservations')) is int and o['stableObservations']>=2 and o.get('selectedCount')==1,'UNSTABLE_CREATION_PROOF')
    u=conversation(o.get('url'));require(u.startswith(project+'/c/') and u!=old,'NOT_NEW_SAME_PROJECT_CONVERSATION')
    return u

def register_created(dbpath,o,n,pins,project,old,bind):
    u=check_observation(o,n,project,old,bind)
    evidence=canonical({'observation':o,'evidenceFiles':pins}); h=sha(evidence)
    # Exclusive database allocation. No append to a previous initial-registration lab.
    with dbpath.open('xb'):pass
    with closing(sqlite3.connect(dbpath,timeout=3,isolation_level=None)) as db:
        db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=EXTRA');db.execute('PRAGMA foreign_keys=ON')
        db.executescript('''CREATE TABLE run (singleton INTEGER PRIMARY KEY CHECK(singleton=1), phase TEXT NOT NULL CHECK(phase IN ('INITIALIZING','INITIALIZED')));
CREATE TABLE chats (logical_id TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=1), url TEXT NOT NULL UNIQUE, predecessor TEXT, evidence_sha TEXT NOT NULL, PRIMARY KEY(logical_id,generation));
CREATE TABLE events (seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL, sha TEXT NOT NULL, at_ns INTEGER NOT NULL);''')
        db.execute('BEGIN IMMEDIATE')
        try:
            db.execute("INSERT INTO run VALUES(1,'INITIALIZING')")
            db.execute('INSERT INTO chats VALUES(?,1,?,NULL,?)',('created-test-chat',u,h))
            db.execute('INSERT INTO events(kind,data,sha,at_ns) VALUES(?,?,?,?)',('INITIAL_CREATED_REGISTERED',evidence,h,time.time_ns()))
            db.execute("UPDATE run SET phase='INITIALIZED' WHERE singleton=1")
            db.execute('COMMIT')
        except BaseException:db.execute('ROLLBACK');raise
    with closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        require(db.execute('PRAGMA quick_check').fetchone()==('ok',),'DB_INTEGRITY')
        require(db.execute('SELECT * FROM chats').fetchall()==[('created-test-chat',1,u,None,h)],'DB_READBACK_DRIFT')
        require(db.execute('SELECT phase FROM run').fetchone()==('INITIALIZED',),'DB_PHASE_DRIFT')
        require(db.execute('SELECT kind,sha FROM events').fetchall()==[('INITIAL_CREATED_REGISTERED',h)],'DB_EVENT_DRIFT')
    return {'logicalId':'created-test-chat','generation':1,'conversationSha256':sha(u),'evidenceSha256':h,'state':'INITIALIZED','quickCheck':'ok','registrationMode':'automatic'}

