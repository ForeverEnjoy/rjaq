"""Independently check the running GNU time wrapper by inode and SHA-256 on Linux."""
import argparse, datetime, hashlib, json, os, select, time
from pathlib import Path
from meter import TIME_SHA256

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def check(condition):
    if not condition:raise RuntimeError('timer evidence differs')

def digest(p):
    with Path(p).open('rb') as f:
        h=hashlib.file_digest(f,'sha256').hexdigest()
    check(h==TIME_SHA256)
    return h

def main():
    p=argparse.ArgumentParser()
    p.add_argument('pid',type=int)
    p.add_argument('private_paths',type=Path)
    p.add_argument('records',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    arg=Path(json.loads(a.private_paths.read_bytes())['time'])
    target=arg.resolve(strict=True)
    identity=target.stat()
    def snapshot():
        check(arg.resolve(strict=True)==target)
        check(os.path.samestat(identity,target.stat()) and arg.samefile(target))
        return dict(observed=now(),argument_sha256=digest(arg),resolved_sha256=digest(target),same_file=True)
    fd=os.pidfd_open(a.pid)
    record=dict(before=snapshot(),before_warmups=not (a.records/'samples.jsonl').exists(),wrappers=[])
    def store():
        a.output.write_text(json.dumps(record,indent=2)+'\n')
    store()
    checked=set()
    try:
        while not select.select([fd],[],[],0.25)[0]:
            for entry in os.scandir('/proc'):
                if not entry.name.isdecimal() or int(entry.name)<=a.pid:continue
                try:
                    pid=int(entry.name)
                    if pid in checked or os.getpgid(pid)!=pid:continue
                    loc=Path(entry.path)
                    if int((loc/'stat').read_bytes().rsplit(b') ',1)[1].split()[1])!=a.pid:continue
                    exe=loc/'exe'
                    if not exe.samefile(target):continue
                    path=exe.resolve(strict=True)
                    h=digest(exe)
                    check(path==target and exe.samefile(target))
                    stage='rounds' if (a.records/'samples.jsonl').exists() else 'screen'
                    record['wrappers'].append(dict(observed=now(),stage=stage,same_file=True,executable_sha256=h))
                    checked.add(pid)
                    store()
                except (ProcessLookupError,FileNotFoundError,PermissionError):
                    continue
    finally:
        os.close(fd)
    record['after']=snapshot()
    store()

if __name__=='__main__':main()
