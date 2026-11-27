"""CL1 input validator. No browser, subprocess, or execution effects."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

MAX_BYTES = 2_000_000
SPECIAL = {'END', 'RESUME_ORIGIN', 'ROTATE_CHAT'}
IDENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')

class Invalid(ValueError):
    pass

def require(condition, reason):
    if not condition:
        raise Invalid(reason)

def object_keys(obj, required, optional=()):
    require(type(obj) is dict, 'expected object')
    require(set(required) <= obj.keys() <= set(required) | set(optional), 'missing or unknown field')

def unique_pairs(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, 'duplicate JSON key')
        result[k] = v
    return result

def integer(value, lo, hi):
    require(type(value) is int and lo <= value <= hi, 'integer outside limit')

def identifier(value):
    require(type(value) is str and IDENT.fullmatch(value) is not None and value not in SPECIAL, 'invalid identifier')

def prompt(value):
    require(type(value) is str and bool(value.strip()) and len(value) <= 100_000 and '\x00' not in value, 'invalid prompt')

def conversation(value):
    require(type(value) is str, 'invalid conversation URL')
    u = urlsplit(value)
    require(u.scheme == 'https' and u.netloc == 'chatgpt.com' and not u.query and not u.fragment and re.fullmatch(r'/c/[A-Za-z0-9_-]{1,128}', u.path) is not None and value == 'https://chatgpt.com'+u.path, 'unsupported initial conversation URL')
    return value

def parse_txt(text):
    parts = re.split(r'^---PROMPT---[ \t]*\r?$', text, flags=re.M)
    require(1 <= len(parts) <= 1000, 'prompt count outside limit')
    for part in parts:
        prompt(part.strip())
    return {'format':'TXT','prompts':len(parts),'requiresInitialChat':True}

def parse_flow(text):
    f = json.loads(text, object_pairs_hook=unique_pairs, parse_constant=lambda _: (_ for _ in ()).throw(Invalid('non-finite JSON number')))
    object_keys(f, ('version','name','start','chats','settings','steps'))
    require(f['version']=='1.0','unsupported version')
    identifier(f['name']); identifier(f['start'])
    s=f['settings']; object_keys(s, ('allowDynamicSteps','maxTotalMessages','maxDurationSeconds','maxRotationsPerChat','maxDynamicSteps'))
    require(type(s['allowDynamicSteps']) is bool, 'invalid allowDynamicSteps')
    for k,lo,hi in [('maxTotalMessages',1,10000),('maxDurationSeconds',1,86400),('maxRotationsPerChat',0,100),('maxDynamicSteps',0,1000)]:
        integer(s[k],lo,hi)
    require(s['allowDynamicSteps'] or s['maxDynamicSteps']==0,'dynamic steps disabled')
    chats=f['chats']; require(type(chats) is list and 1<=len(chats)<=32,'invalid chats')
    ids=set(); urls=set()
    for c in chats:
        object_keys(c, ('id','initialization')); identifier(c['id']); require(c['id'] not in ids,'duplicate chat id'); ids.add(c['id'])
        i=c['initialization']; object_keys(i,('mode',),('conversationUrl',))
        if i['mode']=='create': require('conversationUrl' not in i,'create must not specify URL')
        elif i['mode']=='existing':
            u=conversation(i.get('conversationUrl')); require(u not in urls,'duplicate physical conversation'); urls.add(u)
        else: raise Invalid('invalid initialization mode')
    steps=f['steps']; require(type(steps) is list and 1<=len(steps)<=1000,'invalid steps')
    stepids=set(); edges={}
    for step in steps:
        object_keys(step,('id','chat','prompt','maxAttempts'),('next','on','allowDynamicSteps'))
        identifier(step['id']); require(step['id'] not in stepids,'duplicate step'); stepids.add(step['id'])
        identifier(step['chat']); require(step['chat'] in ids,'unregistered chat'); prompt(step['prompt']); integer(step['maxAttempts'],1,1000)
        require('next' in step or 'on' in step,'missing transition')
        if 'allowDynamicSteps' in step: require(type(step['allowDynamicSteps']) is bool and (not step['allowDynamicSteps'] or s['allowDynamicSteps']),'invalid step expansion permission')
        dest=[]
        if 'next' in step: dest.append(step['next'])
        if 'on' in step:
            routes=step['on']; require(type(routes) is dict and bool(routes),'invalid routes')
            for event,target in routes.items():
                require(re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',event) is not None,'invalid event'); dest.append(target)
        require(all(type(d) is str for d in dest),'invalid destination'); edges[step['id']]=dest
    require(f['start'] in stepids,'unknown start')
    require(all(d in stepids|SPECIAL for ds in edges.values() for d in ds),'unknown transition')
    reached=set(); todo=[f['start']]
    while todo:
        i=todo.pop()
        if i in reached or i in SPECIAL: continue
        reached.add(i); todo.extend(edges[i])
    require(reached==stepids,'unreachable step')
    require(any('END' in edges[i] for i in reached),'no explicit END route')
    return {'format':'JSON','steps':len(steps),'logicalChats':len(chats),'maxTotalMessages':s['maxTotalMessages']}

def validate(path):
    p=Path(path)
    require(p.suffix.lower() in ('.txt','.json'),'unsupported extension')
    with p.open('rb') as stream: raw=stream.read(MAX_BYTES+1)
    require(len(raw)<=MAX_BYTES,'input too large')
    text=raw.decode('utf-8-sig')
    summary=parse_txt(text) if p.suffix.lower()=='.txt' else parse_flow(text)
    return {'status':'CL1_INPUT_VALID','sha256':hashlib.sha256(raw).hexdigest(),**summary,'dispatches':0}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('path'); args=parser.parse_args()
    try: print(json.dumps(validate(args.path),ensure_ascii=False)); return 0
    except (ValueError, OSError, RecursionError) as e:
        print(json.dumps({'status':'CL1_INPUT_INVALID','reason':str(e),'dispatches':0},ensure_ascii=False)); return 1

if __name__=='__main__': raise SystemExit(main())
