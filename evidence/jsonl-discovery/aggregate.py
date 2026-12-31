"""Aggregate all three single-core measurements, excluding one warm-up per group and run."""
import json
from pathlib import Path
import statistics
from hashlib import sha256

def summarize(root):
    files = ['timing.json','timing-b.json','timing-c.json']
    parts = [json.loads((root/name).read_bytes()) for name in files]
    if not all(x['sha256']==parts[0]['sha256'] and x['stats']==parts[0]['stats']
               and x['platform']==parts[0]['platform'] for x in parts):
        raise ValueError('different binaries, progress, or environments')
    report = {}
    for f in ['small','discarded','nested','selected']:
        row = {}
        for m in ['discover','evaluate','serial','stable','current']:
            readings = [r for a in parts for r in a['samples']
                        if r['case']==f and r['mode']==m and not r['warmup']]
            if len(readings)!=15 or any(r['exit'] or r['timeout'] or r['memory_limit'] for r in readings):
                raise ValueError((f,m))
            row[m] = {k:statistics.median(v[k] for v in readings) for k in ('wall_ns','peak_kib')}
            row[m]['wall_ns_by_run'] = [s['summary'][f][m]['wall_ns'] for s in parts]
        for key,x,y in [('discovery_pct','evaluate','serial'),('main_pct','current','stable')]:
            row[key] = round(100 * (row[x]['wall_ns']/row[y]['wall_ns']-1),1)
        report[f] = row
    return dict(samples=360,warmups=60,
                inputs={name:sha256((root/name).read_bytes()).hexdigest() for name in files}, medians=report)

if __name__=='__main__':
    print(json.dumps(summarize(Path(__file__).resolve().parent),indent=2))
