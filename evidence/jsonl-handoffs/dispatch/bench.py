"""Time #307 first, then compare two dispatch sizes in one verdict executable."""
import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cases

NAMES = ('field', 'sparse', 'skew', 'outlier')
WORKERS = (1, 2, 4, 8)
SEED = 712
WINDOW = 524288
RELEASE = '649d7c5bd804411583295a50d10bdac29aca4d632bfb7d2eb65a86ddd3ded4b5'
LATENCY = 'fa8d17377fc82c92fdea8776520905d91eb60b1eb1330bbf96855f476305da91'
BASE = '5a6030652929b97d27223337f1c63b91ac1adf25'
ENV = dict(PATH='/usr/bin:/bin', TZ='UTC', LC_ALL='C.UTF-8', NO_COLOR='1', USER='bench')


def require(ok, *detail):
    if not ok:
        raise ValueError(detail)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    return sha(path.read_bytes())


def digest(data):
    return dict(sha256=sha(data), bytes=len(data))


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')


def parse(kind):
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('stable', 'current', 'stock', 'paired', 'data', 'out'):
        p.add_argument('--'+key, type=Path, required=True)
    if kind == 'timing':
        p.add_argument('--timer', type=Path, required=True)
        p.add_argument('--repo', type=Path, required=True)
    else:
        p.add_argument('--count', type=Path, required=True)
    a = p.parse_args()
    paths = {k:v.resolve(strict=True) for k,v in vars(a).items() if k not in ('data','out','repo')}
    require(identity(paths['stable']) == RELEASE, 'unexpected stable release')
    if kind == 'timing':
        paths['latency'] = (a.repo/'scripts/jsonl_first_result.py').resolve(strict=True)
        require(identity(paths['latency']) == LATENCY, 'unexpected first-result observer')
    for k in ('paired', 'count'):
        if k not in paths:
            continue
        marker = read(paths[k].with_name(k+'.json'))
        require(marker['base']==BASE and marker['flavor']==k and not marker['dev'], k, 'identity')
        require(marker['sha256']==identity(paths[k])==marker['steps']['verdict']['sha256'], k, 'binary')
        require(all(x['status']==0 for x in marker['steps'].values()), k, 'proof status')
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = a.data.resolve()
    manifest = cases.generate(data)
    return paths, data, out, {k:manifest[k] for k in NAMES}


def identities(paths):
    return {k:identity(p) for k,p in paths.items()}


def argv(spec):
    return ['-c', spec['filter'], spec['input']['path']]


def schedule():
    # Measure the merged implementation in full before testing the two
    # settings. Each comparison pair is adjacent and uses one executable.
    rng = random.Random(SEED)
    for phase in ('baseline','paired'):
        for rep in range(6):
            if phase == 'baseline':
                group = [(case, endpoint, n, 64 if n else 0)
                         for case in NAMES for endpoint,n in
                         [('stock',k) for k in WORKERS]+[('stock',0),('stable',0),('current',0)]]
                rng.shuffle(group)
            else:
                group = []
                pairs = list(itertools.product(NAMES, WORKERS))
                rng.shuffle(pairs)
                for case,n in pairs:
                    order = [64,1]
                    if rep:
                        rng.shuffle(order)
                    group.extend((case,'paired',n,batch) for batch in order)
            for case,endpoint,n,batch in group:
                yield dict(phase=phase, repetition=rep, warmup=rep==0, case=case,
                           program=endpoint, workers=n, batch=batch)


def command(job, spec):
    extra = []
    if job['program'] in ('stock','paired'):
        extra = ['one' if job['batch']==1 else 'run', str(job['workers'])]
    return extra + argv(spec)


def measure(observer, paths, job, spec, work):
    args = command(job, spec)
    cost = work/'cost'
    cost.unlink(missing_ok=True)
    cmd = [str(paths['timer']), '-q', '-o', 'cost', '-f', '%M %I %O', '--',
           str(paths[job['program']]), *args]
    env = dict(ENV, HOME=str(work), TMPDIR=str(work))
    start = time.monotonic_ns()
    with subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True) as child:
        try:
            result = observer.collect(observer.observe(child, start, 30))
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        except BaseException:
            observer.stop(child)
            raise
    require(not result['timed_out'] and child.returncode == 0, job, result, child.returncode)
    rss, reads, writes = map(int, cost.read_text().split())
    item = dict(job, args=args, **result, status=child.returncode, rss_kib=rss, block_in=reads,
                block_out=writes, user_us=round(usage.ru_utime*1e6), system_us=round(usage.ru_stime*1e6))
    validate_sample(job, spec, item)
    return item


def validate_sample(job, spec, item):
    require(all(item[k] == v for k,v in job.items()), 'sample identification', job)
    require(item['args']==command(job,spec), 'command', job)
    want = spec['output']
    require(item['stdout']=={k:want[k] for k in ('bytes','sha256')} and item['stderr']==digest(b''),
            'streams', job)
    require(item['status']==0 and item['output']=='complete' and item['trailing_bytes']==0
            and not item['timed_out'], 'status', job)
    require(all(type(item[k]) is int and item[k]>0 for k in
                ('first_record_ns','first_byte_ns','exit_ns','rss_kib')), 'positive measurement', job)
    require(item['first_byte_ns']<=item['first_record_ns'], 'first result', job)
    require(all(type(item[k]) is int and item[k]>=0 for k in
                ('block_in','block_out','user_us','system_us')), 'resources', job)


def metrics(spec, sample):
    wall = sample['exit_ns']
    cpu = sample['user_us'] + sample['system_us']
    return dict(wall_ns=wall, user_us=sample['user_us'], system_us=sample['system_us'], cpu_us=cpu,
                cpu_cores=cpu*1000/wall, first_ns=sample['first_record_ns'], rss_kib=sample['rss_kib'],
                rows_per_s=spec['input']['rows']*1e9/wall, outputs_per_s=spec['output']['rows']*1e9/wall,
                mib_per_s=spec['input']['bytes']*1e9/(1048576*wall))


def key(job):
    return '.'.join(map(str,(job['case'],job['program'],job['workers'],job['batch'])))


def summarize(samples, specs):
    groups = {}
    jobs = list(schedule())
    require(len(samples)==len(jobs)==360, 'sample count')
    for spec, sample in zip(jobs, samples):
        data = specs[spec['case']]
        validate_sample(spec,data,sample)
        if not spec['warmup']:
            groups.setdefault(key(spec),[]).append(metrics(data,sample))
    require(len(groups)==60, 'group count')
    result = {}
    for name,runs in sorted(groups.items()):
        require(len(runs)==5, name, 'eligible repetitions')
        med = {k:statistics.median(run[k] for run in runs) for k in runs[0]}
        result[name] = dict(med, min_wall_ns=min(r['wall_ns'] for r in runs),
                            max_wall_ns=max(r['wall_ns'] for r in runs),
                            max_rss_kib=max(r['rss_kib'] for r in runs))
    return result


def hardware():
    cpus = sorted(os.sched_getaffinity(0))
    def read(cpu,k):
        return int(Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/{k}').read_text())
    cores = [[read(c,'physical_package_id'),read(c,'core_id')] for c in cpus]
    require(len(cpus)==len({tuple(c) for c in cores})==8,'bind to eight distinct cores',cpus,cores)
    model = next(s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
                 if s.startswith('model name'))
    return dict(kernel=platform.release(),arch=platform.machine(),cpu=model,logical=cpus,
                package_core=cores,python=platform.python_version())


def main():
    paths, data, out, specs = parse('timing')
    sys.path.insert(0,str(paths['latency'].parent))
    import jsonl_first_result as observer
    host = hardware()
    hashes = identities(paths)
    samples = []
    start = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name in {s['input']['path'] for s in specs.values()}:
            (work/name).symlink_to(data/name)
        previous = None
        with (out/'samples.jsonl').open('x') as log:
            for job in schedule():
                where = job['phase'],job['repetition']
                if where != previous:
                    print(*where, 'completed',len(samples),flush=True)
                    previous=where
                item = measure(observer,paths,job,specs[job['case']],work)
                samples.append(item)
                log.write(json.dumps(item,separators=(',',':'))+'\n')
                log.flush()
    require(hardware()==host and hashes==identities(paths), 'changed executable or affinity')
    specs_after = cases.generate(data)
    require(all(specs_after[k]==s for k,s in specs.items()),'changed fixtures')
    write(out/'timing.json', dict(base=BASE, seed=SEED, started_utc=start, platform=host, sha256=hashes,
         spec=specs, samples_sha256=identity(out/'samples.jsonl'), summary=summarize(samples,specs)))
    print('PASS',len(samples),'observations including 60 warmups')


if __name__=='__main__':
    main()
