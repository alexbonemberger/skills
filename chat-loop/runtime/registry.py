"""CL2-A: explicit initial registration, no send/create/rotate authority."""
import hashlib, json, sqlite3, time
from contextlib import closing
from pathlib import Path
from validate import conversation, identifier, require

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def select(observation, requested):
    conversation(requested)
    require(observation.get('status') == 'OBSERVED', 'native observation unavailable')
    require(observation.get('windowErrors') == 0, 'incomplete window observation')
    matches = [x for x in observation['rows'] if x.get('url') == requested]
    require(len(matches) == 1, 'exact selected conversation not uniquely observed')
    match = matches[0]
    require(match.get('addressUnfocused') is True and match.get('selectedCount') == 1, 'unverified selection')
    require(type(match.get('hwnd')) is int and match['hwnd'] > 0 and type(match.get('pid')) is int and match['pid'] > 0 and bool(match.get('tab')), 'missing observation identity')
    return match

def register(dbpath, logical_id, requested, observation):
    identifier(logical_id)
    match = select(observation, requested)
    evidence = canonical(match)
    with closing(sqlite3.connect(dbpath, timeout=3, isolation_level=None)) as db:
        db.execute('PRAGMA journal_mode=DELETE'); db.execute('PRAGMA synchronous=EXTRA')
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript('''CREATE TABLE IF NOT EXISTS run (singleton INTEGER PRIMARY KEY CHECK(singleton=1), phase TEXT NOT NULL CHECK(phase IN ('INITIALIZING','INITIALIZED')));
CREATE TABLE IF NOT EXISTS chats (logical_id TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=1), url TEXT NOT NULL UNIQUE, predecessor TEXT, evidence_sha TEXT NOT NULL, PRIMARY KEY(logical_id,generation));
CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL, sha TEXT NOT NULL, at_ns INTEGER NOT NULL);''')
        db.execute('BEGIN IMMEDIATE')
        try:
            db.execute("INSERT OR IGNORE INTO run VALUES(1,'INITIALIZING')")
            require(db.execute('SELECT phase FROM run').fetchone()[0] == 'INITIALIZING','registration closed')
            db.execute('INSERT INTO chats VALUES(?,1,?,NULL,?)',(logical_id,requested,sha(evidence)))
            db.execute('INSERT INTO events(kind,data,sha,at_ns) VALUES(?,?,?,?)',('INITIAL_EXISTING_REGISTERED', evidence,sha(evidence),time.time_ns()))
            db.execute("UPDATE run SET phase='INITIALIZED' WHERE singleton=1")
            db.execute('COMMIT')
        except BaseException:
            db.execute('ROLLBACK'); raise
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','database integrity')
        row=db.execute('SELECT logical_id,generation,url,evidence_sha FROM chats').fetchone()
        require(row==(logical_id,1,requested,sha(evidence)),'registration readback drift')
    return {'logicalId':logical_id,'generation':1,'conversationSha256':sha(requested),'evidenceSha256':sha(evidence),'state':'INITIALIZED','quickCheck':'ok'}
