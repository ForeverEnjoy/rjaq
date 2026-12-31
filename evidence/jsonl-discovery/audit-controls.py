"""Recompute all 72 ordinary CLI controls and check executable identities without the binaries."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
def read(path):
    return json.loads((root / path).read_bytes())

def need(condition, msg):
    if not condition:
        raise ValueError(msg)

def decode(data):
    dec = json.JSONDecoder()
    text = data.decode()
    at = 0
    while at < len(text):
        if text[at].isspace():
            at += 1
            continue
        value,at = dec.raw_decode(text,at)
        yield value

def kind(value):
    return {int:'number',str:'string',bool:'boolean',type(None):'null'}[type(value)]

def render(rows, q):
    def emit(row):
        n = row.get('n')
        return {'.n':n,'.':row,'.n | type':kind(n),'[.n]':[n]}[q]
    return b''.join((json.dumps(emit(r),separators=(',',':'),ensure_ascii=False)+'\n').encode()
                    for r in rows)

def check(folder):
    observed = read('controls.json')
    timing = read('timing.json')
    build = read('build.json')
    survey = read('peers/run.json')
    need(observed['binaries']=={k:timing['sha256'][k] for k in ('stable','current')},'timing binaries')
    need(build['verified_cli']==observed['binaries']['current'] and
         build['stable']['sha256']==observed['binaries']['stable'],'CLI identities')
    need(survey['gnu_time']==timing['sha256']['timer']==build['time_digest'] and
         survey['hashes']['meter.py']==timing['sha256']['meter']==sha256((root/'peers/meter.py').read_bytes()).hexdigest(),
         'timer identities')
    data = read(folder / 'files.json')
    want = []
    for f in ['small','discarded','nested','selected','tail-error','empty','spacing','escape','outlier']:
        rows = []
        try:
            rows.extend(decode((folder/(f+'.jsonl')).read_bytes()))
        except json.JSONDecodeError as e:
            need(f=='tail-error' and e.lineno==2 and e.colno in (17,18) and e.doc.splitlines()[1]=='{"n":2,"tail":[1,]}',('tail',e))
        need(len(rows)==data[f]['rows'],f)
        for q in ['.n', '.', '.n | type','[.n]']:
            out = render(rows,q)
            for mode in ['file','pipe']:
                name = f+'.jsonl'
                argv = ['-c','--json-errors',q]+([name] if mode=='file' else [])
                stderr = ''
                if f=='tail-error':
                    file = name if mode=='file' else '<stdin>'
                    d = dict(kind='diagnostic',line=2,byte=17,file=file,category='input',
                             message='input starting at line 2: expected JSON value at byte 17',
                             status=5,code='invalid_input')
                    stderr = json.dumps(d,separators=(',',':'))+'\n'
                want.append(dict(case=f,mode=mode,argv=argv,input=data[f]['input'],
                                 code=5 if stderr else 0,bytes=len(out),
                                 stdout_sha256=sha256(out).hexdigest(),stderr=stderr))
    got = observed['comparisons']
    need(len(want)==len(got)==72,'controls')
    for a,b in zip(want,got,strict=True):
        need(a==b,(a,b))
    print('PASS  72 public CLI controls, timer identities and binary digests')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable,'-IBS',root/'generate.py',tmp],check=True,stdout=subprocess.DEVNULL)
        check(Path(tmp))
