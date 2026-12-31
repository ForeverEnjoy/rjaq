"""Offline Linux sampling of .n on four regular files. Supply private absolute paths."""
import argparse, datetime, hashlib, json, os, platform, random, re, signal, sys, tempfile
from pathlib import Path
from identity import HERE, file_sha, files, isolate, verify_version
from meter import ENV, MAX_KIB, MAX_NS, TIME_SHA256, trial
from profiles import profiles, FILES, SEED, STDIN

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def short(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())

def fixtures(folder):
    items={}
    for name in FILES:
        source=folder/(name+'.jsonl')
        target=source.with_suffix('.out')
        reference=target.read_bytes()
        rows=source.read_bytes().splitlines()
        independent=b''.join((json.dumps(json.loads(row)['n'],ensure_ascii=False,separators=(',',':'))+'\n').encode() for row in rows)
        assert independent==reference and reference
        items[name]=dict(rows=len(rows),input=short(source.read_bytes()),output=short(reference))
    return items

def redact(buf,wd):
    text=buf[:240].decode(errors='replace').replace(str(wd),'{work}')
    text=re.sub(r'/[^\s\x22\x27:]+/[^\s\x22\x27:]+','{path}',text)
    return re.sub('jonq_ndjson_[a-zA-Z0-9_-]+.json','jonq_ndjson_{nonce}.json',text)[:160]

def sample(name,case,index,paths,folder):
    source=folder/(case+'.jsonl')
    expected=source.with_suffix('.out').read_bytes()
    spec=profiles()[name]
    argv=paths['commands'][name]+[s.replace('{file}',source.name).replace('{polars_root}',paths['polars_root']) for s in spec['args']]
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        wd=Path(scratch)
        (wd/source.name).symlink_to(source)
        row=trial(argv,source,wd,paths['time'],stdin=name in STDIN)
        out=(wd/'stdout').read_bytes()
        err=(wd/'stderr').read_bytes()
        row.update(stdout=short(out),stderr=short(err),tool=name,case=case,group=spec['group'],round=index)
        row['match']=(not row['timeout'] and not row['memory_limit'] and row['exit']==0 and not err and out==expected)
        if not row['match']:
            row['diagnostic']=redact(err,wd)
            row['prefix']=redact(out,wd)
            if out!=expected:
                row['first_difference']=next((i for i,(x,y) in enumerate(zip(out,expected)) if x!=y),min(len(out),len(expected)))
        return row

def main():
    if not __debug__: raise ValueError('Assertions must be enabled')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',type=Path)
    parser.add_argument('data',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('cpu',type=int)
    parser.add_argument('--probe-only',action='store_true')
    opts=parser.parse_args()
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    dest=opts.destination.resolve()
    dest.mkdir(parents=True,exist_ok=True)
    os.sched_setaffinity(0,{opts.cpu})
    assert os.sched_getaffinity(0)=={opts.cpu}
    isolate()
    paths=json.loads(opts.paths.read_bytes())
    identities=json.loads((HERE/'programs.json').read_bytes())['programs']
    files(paths,identities)
    versions={n:verify_version(paths,n,v) for n,v in identities.items()}
    data=opts.data.resolve()
    inputs=fixtures(data)
    start=utc()
    schedule=[(name,case) for name in profiles() for case in FILES]
    ready=[]
    with (dest/'probes.jsonl').open('x') as f:
        for name,case in schedule:
            row=sample(name,case,-1,paths,data)
            print(json.dumps(row,separators=(',',':')),file=f,flush=True)
            if row['match']:
                ready.append((name,case))
            else:
                print(name,case,row['exit'],row['stdout']['bytes'],row['prefix'][:38],row['diagnostic'][:66],flush=True)
    probed=utc()
    print('TO TIME',len(ready),'OF',len(schedule),flush=True)
    if opts.probe_only:return
    assert all(('rjaq',case) in ready for case in FILES)
    rng=random.Random(SEED)
    with (dest/'samples.jsonl').open('x') as f:
        for index in range(6):
            rng.shuffle(ready)
            for name,case in ready:
                row=sample(name,case,index,paths,data)
                print(json.dumps(row,separators=(',',':')),file=f,flush=True)
                if not row['match']:print('FAILED',name,case,index,flush=True)
            print('ROUND',index,utc(),flush=True)
    finished=utc()
    assert inputs==fixtures(data)
    files(paths,identities)
    model=next(line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name'))
    meta=dict(started=start,probed=probed,finished=finished,cpu=opts.cpu,cpu_model=model,system=platform.system(),
              kernel=platform.release(),architecture=platform.machine(),python=platform.python_version(),
              env=ENV,limits=dict(max_kib=MAX_KIB,max_ns=MAX_NS),seed=SEED,gnu_time=TIME_SHA256,
              versions=versions,commands=profiles(),inputs=inputs,warmups=1,measured=5,
              hashes={n:file_sha(HERE/n) for n in ('meter.py','identity.py','profiles.py','run.py','programs.json')},
              logs={n:file_sha(dest/n) for n in ('probes.jsonl','samples.jsonl')})
    (dest/'run.json').write_text(json.dumps(meta,indent=2)+'\n')

if __name__=='__main__':main()
