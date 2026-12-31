"""Replay one-core timings on identical regular files. Trace and counter runs are separate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
from statistics import median
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / 'peers'))
import meter

p = argparse.ArgumentParser()
for k in ['stable', 'current', 'timer']:
    p.add_argument('--'+k, type=Path, required=True)
p.add_argument('--adapter', type=Path, default=root / 'adapter' / 'plain.verdict')
p.add_argument('--data', type=Path, default=root / 'data')
p.add_argument('--out', type=Path, default=root / 'timing.json')
a = p.parse_args()
tools = {k:getattr(a,k).resolve() for k in ('stable','current','timer','adapter')}
tools['meter'] = Path(meter.__file__).resolve()
spec = json.loads((a.data / 'files.json').read_text())
names = ['small', 'discarded', 'nested', 'selected']
modes = ['stable', 'current', 'serial', 'discover', 'evaluate']
affinity = sorted(os.sched_getaffinity(0))
def require(x, detail):
    if not x:
        raise SystemExit(str(detail))
require(len(affinity)==1, 'run on one logical CPU with taskset')
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identities():
    return {k:sha(v) for k,v in tools.items()}
def version(k):
    t = subprocess.run([tools[k],'--version'], capture_output=True, check=True)
    return (t.stdout + t.stderr).decode().strip()
def verify_data():
    for f in names:
        s = spec[f]
        for suffix, key in [('jsonl','input'),('tsv','ranges'),('out','output')]:
            require(sha(a.data/(f+'.'+suffix))==s[key],(f,suffix))
verify_data()
ids = identities()
delays = []
rng = random.Random(711)
summary = {}
stats = {}
for rep in range(6):
    order = [(f,m) for f in names for m in modes]
    rng.shuffle(order)
    for f,m in order:
        src = (a.data / (f+'.jsonl')).resolve()
        s = spec[f]
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            (w / src.name).symlink_to(src)
            adapter = m not in ('stable','current')
            cmd = ([str(tools['adapter']), m, src.name,'524288','stats.json'] if adapter
                   else [str(tools[m]),'-c','.n',src.name])
            r = meter.trial(cmd,src,w,tools['timer'])
            expected = b'' if m=='discover' else (a.data/(f+'.out')).read_bytes()
            require(r['exit']==0 and not r['timeout'] and not r['memory_limit']
                    and (w/'stdout').read_bytes()==expected and not (w/'stderr').read_bytes(),
                    (rep,f,m,r,(w/'stderr').read_bytes()[:150]))
            if adapter:
                rows = s['rows'] if m!='serial' else 0
                fields = dict(mode=m,window=524288,width=0,input_bytes=s['bytes'],ready=rows,
                              committed=rows,committed_end=s['bytes']-1 if rows else 0,
                              range_bytes=s['bytes']-rows if rows else 0,largest=s['largest'] if rows else 0,
                              evaluated=rows if m=='evaluate' else 0,serial_rows=s['rows'] if not rows else 0,
                              fallback=False,discovery=None,evaluation=None,serial=None)
                actual = json.loads((w/'stats.json').read_text())
                require(actual==fields,(f,m,actual,fields))
                stats[f+'.'+m] = actual
            delays.append(dict(repetition=rep,warmup=not rep,case=f,mode=m,
                               stdout=sha(w/'stdout'),stderr=sha(w/'stderr'),**r))
    print('passed round',rep,flush=True)
for f in names:
    summary[f] = {}
    for m in modes:
        runs = [r for r in delays if r['case']==f and r['mode']==m and not r['warmup']]
        require(len(runs)==5, (f,m,len(runs)))
        row = {key:median(r[key] for r in runs) for key in ('wall_ns','peak_kib')}
        summary[f][m] = dict(row, max_peak_kib=max(r['peak_kib'] for r in runs),
                            min_ns=min(r['wall_ns'] for r in runs),max_ns=max(r['wall_ns'] for r in runs))
verify_data()
require(ids==identities(), 'binary or harness changed')
record = dict(seed=711,versions={k:version(k) for k in ('stable','current')},sha256=ids,
              platform=dict(kernel=platform.release(),arch=platform.machine(),python=platform.python_version(),
                            affinity=affinity),stats=stats,summary=summary,samples=delays)
a.out.write_text(json.dumps(record,indent=2)+'\n')
print('passed',len(delays),'calls including',len(modes)*len(names),'warmups')
