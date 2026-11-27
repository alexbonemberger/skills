import json, os, subprocess, sys, tempfile, hashlib
from pathlib import Path
from registry import register
from validate import conversation

def main():
    report={'status':'CL2A_NATIVE_PENDING','dispatches':0,'newChats':0,'mainAltoModified':False,'published':False}
    try:
        target=sys.stdin.readline().strip(); conversation(target)
        worker=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        p=subprocess.run([str(worker),'-NoLogo','-NoProfile','-NonInteractive','-STA','-ExecutionPolicy','RemoteSigned','-File',str(Path(__file__).with_name('Observe-Edge.ps1'))],capture_output=True,timeout=45,check=False)
        if p.returncode: raise RuntimeError('UIA_WORKER_EXIT_'+str(p.returncode))
        observed=json.loads(p.stdout.decode('utf-8-sig'))
        report['observationStatus']=observed.get('status')
        if observed.get('status')!='OBSERVED':
            report['workerDiagnostic']={k:observed.get(k) for k in ('reason','message')};raise RuntimeError('UIA_PROBE_FAILED')
        report['stableSelectedChats']=len(observed['rows']);report['windowErrors']=observed['windowErrors']
        from registry import select
        select(observed,target)
        base=Path(os.environ['LOCALAPPDATA'])/'Skill'/'chat-loop'/'cl2a';base.mkdir(parents=True,exist_ok=True)
        path=Path(tempfile.mkdtemp(prefix='run-',dir=base))/'registry.sqlite'
        report['registryPath']=str(path)
        report['registration']=register(path,'test-chat',target,observed)
        report['registrySha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        report['status']='CL2A_EXISTING_CHAT_REGISTERED_NATIVE'
    except Exception as e:
        report['status']='CL2A_NOT_QUALIFIED';report['reason']=str(e);report['errorType']=type(e).__name__
    print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':main()
