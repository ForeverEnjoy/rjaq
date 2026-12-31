"""Byte comparisons on normal invocations of the two public CLIs. No probe flags."""
import sys, argparse, subprocess, hashlib, json, tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument('--stable', type=Path, required=True)
p.add_argument('--current', type=Path, required=True)
p.add_argument('--data', type=Path, default=root/'data')
p.add_argument('--out', type=Path, default=root/'controls.json')
a = p.parse_args()

def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, context):
    if not ok:
        raise SystemExit(str(context))
bins = {k:getattr(a,k).resolve() for k in ('stable','current')}
def identity(): return {k:sha(path.read_bytes()) for k,path in bins.items()}
before = identity()
records = []
def call(exe, argv, directory, payload):
    r = subprocess.run([exe,*argv], input=payload, capture_output=True, cwd=directory, timeout=60)
    return r.returncode, r.stdout, r.stderr
for key in ['small','discarded','nested','selected','tail-error','empty','spacing','escape','outlier']:
    path = (a.data/(key+'.jsonl')).resolve()
    raw = path.read_bytes()
    expectation = path.with_suffix('.out').read_bytes()
    with tempfile.TemporaryDirectory() as temp:
        (Path(temp)/path.name).symlink_to(path)
        for query in ['.n', '.', '.n | type', '[.n]']:
            for transport in ('file','pipe'):
                argv = ['-c','--json-errors',query] + ([path.name] if transport=='file' else [])
                result = [call(b,argv,temp,raw if transport=='pipe' else b'') for b in bins.values()]
                spec = (key,transport,query)
                require(result[0]==result[1],('CLI mismatch',spec))
                code,out,err = result[0]
                if query=='.n':
                    require(out==expectation,('oracle mismatch',spec))
                if key=='tail-error':
                    d = json.loads(err)
                    require(code==d.get('status')==5 and d.get('code')=='invalid_input' and
                            d.get('line')==2 and d.get('byte')==17,(spec,d))
                    check = {'.n':b'1\n','.':b'{"n":1}\n','.n | type':b'"number"\n','[.n]':b'[1]\n'}
                    require(out==check[query],(spec,'prefix'))
                else:
                    require(code==0 and not err,(spec,code,err[:130]))
                records.append(dict(case=key,mode=transport,argv=argv,input=sha(raw),code=code,
                                    bytes=len(out),stdout_sha256=sha(out),stderr=err.decode()))
require(identity()==before,'executable changed')
a.out.write_text(json.dumps(dict(binaries=before, comparisons=records),indent=2)+'\n')
print('passed',len(records),'full-stream comparisons using two CLIs')
