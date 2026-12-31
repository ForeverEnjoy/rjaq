"""Validate the archived commands, bytes, order and statuses. No peer binaries needed."""
from pathlib import Path
from statistics import median
import argparse, hashlib, json, random, re
from profiles import profiles, FILES, SEED
from meter import MAX_NS, MAX_KIB, TIME_SHA256, ENV

ROOT=Path(__file__).resolve().parent
EMPTY=hashlib.sha256(b'').hexdigest()

def read(path):
    return json.loads((ROOT/path).read_bytes())

def load_rows(path):
    return [json.loads(s) for s in (ROOT/path).read_bytes().splitlines()]

def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()

def validate(row,name,case,index,inputs,commands):
    assert (row['tool'],row['case'],row['round'],row['group'])==(name,case,index,commands[name]['group'])
    for stream in ('stdout','stderr'):
        out=row[stream]
        assert isinstance(out['bytes'],int) and out['bytes']>=0 and re.fullmatch('[a-f0-9]{64}',out['sha256'])
        assert (out['bytes']==0)==(out['sha256']==EMPTY)
    assert row['wall_ns']>0
    if row['timeout']:assert row['wall_ns']>=MAX_NS
    if row['peak_kib'] is not None:
        assert row['block_in']>=0 and row['block_out']>=0
        assert (row['peak_kib']>MAX_KIB)==row['memory_limit']
    else:
        assert row['timeout'] or row['memory_limit']
    if row['timeout']:result='timeout'
    elif row['memory_limit']:result='RSS limit'
    elif row['exit']!=0:result='exit '+str(row['exit'])
    elif row['stdout']!=inputs[case]['output']:result='bytes'
    elif row['stderr']['bytes']!=0:result='stderr'
    else:result='match'
    assert row['match']==(result=='match')
    if row['match']:
        assert 0<row['peak_kib']<=MAX_KIB and row['wall_ns']<=MAX_NS
    elif row['stdout']!=inputs[case]['output']:
        assert 0<=row['first_difference']<=min(row['stdout']['bytes'],inputs[case]['output']['bytes'])
    return result

def audit_sources(manifest,jobs,meta):
    support=read('support.json')
    paths=read('paths.example.json')
    assert set(paths['commands'])==set(profiles())==set(support['tools'])
    assert support['gnu_time']['sha256']==TIME_SHA256
    for file,key in [('package-lock.json','package_lock'),('package.json','package'),('generate.py','generator'),
                     ('pilot-meter.py','pilot_sampler'),('pilot.jsonl','pilot'),('pilot-profiles.json','pilot_commands'),
                     ('interrupted.jsonl','interrupted')]:
        assert sha(file)==support[key+'_sha256'],file
    packages=read('package-lock.json')['packages']
    assert set(manifest['excluded'])=={'jqp','jless','gron','jsonl-cli'}
    for n,item in (manifest['programs']|manifest['excluded']).items():
        if n=='jsonl-cli':
            assert 'No published release' in item['reason']
            continue
        doc=support['documentation'][n]
        assert re.fullmatch('[0-9a-f]{40}',doc['blob'])
        assert doc['url'].startswith('https://github.com/'+item['project']+'/blob/')
        if n in ('ndjson-map','jsonfilter'):
            package=packages['node_modules/'+('ndjson-cli' if n=='ndjson-map' else n)]
            assert package['version']==item['tag'] and package['integrity']==item['integrity']
            assert package['resolved']==item['url']
        else:
            assert item['latest_check']['matches'] and item['latest_check']['status']=='200'
        if n not in profiles():continue
        binary=support['tools'][n]
        assert item['sha256']==binary['sha256']
        if 'build_id' in item:assert binary['elf_id']==item['build_id']
        if 'assets' in binary:assert binary['assets'][0]['sha256']==item['archive_sha256']
    pilot_profiles=read('pilot-profiles.json')
    assert set(pilot_profiles)==set(profiles())
    assert {k for k,v in profiles().items() if pilot_profiles[k]!=v}=={'fq','nu','sq','jonq'}
    auxiliary={}
    for tag,commands,count in [('pilot',pilot_profiles,len(jobs)),('interrupted',profiles(),32)]:
        rows=load_rows(tag+'.jsonl')
        assert len(rows)==count
        outcomes=[validate(row,n,c,-1,meta['inputs'],commands) for row,(n,c) in zip(rows,jobs)]
        auxiliary[tag]=dict(rows=len(rows),matches=outcomes.count('match'),timeouts=outcomes.count('timeout'))
    return auxiliary

def check_timer(meta):
    screen,=read('timer-screen.json')
    assert meta['started']<=screen['observed']<=meta['probed']
    assert screen['same_file'] and screen['actual_sha256']==screen['resolved_sha256']==TIME_SHA256
    audit=read('timer-observed.json')
    assert meta['probed']<=audit['before']['observed']<meta['finished']<=audit['after']['observed']
    for key in ('before','after'):
        stage=audit[key]
        assert stage['argument_sha256']==stage['resolved_sha256']==TIME_SHA256 and stage['same_file']
    wrappers=audit['wrappers']
    assert wrappers and not audit['before_warmups']
    assert all(row['stage']=='rounds' and row['same_file'] and row['executable_sha256']==TIME_SHA256
               and meta['probed']<=row['observed']<=meta['finished'] for row in wrappers)
    return dict(screen=1,rounds=len(wrappers),sha256=TIME_SHA256)

def verify(data=None):
    if not __debug__:raise RuntimeError('Use Python without -O')
    meta=read('run.json')
    manifest=read('programs.json')
    assert meta['started']<=meta['probed']<=meta['finished']
    assert (meta['warmups'],meta['measured'],meta['seed'])==(1,5,SEED)
    assert meta['limits']==dict(max_kib=MAX_KIB,max_ns=MAX_NS) and meta['env']==ENV
    assert meta['gnu_time']==TIME_SHA256
    timer_checks=check_timer(meta)
    assert meta['commands']==profiles()
    assert set(meta['hashes'])=={'meter.py','profiles.py','identity.py','programs.json','run.py'}
    assert set(meta['logs'])=={'samples.jsonl','probes.jsonl'}
    for name,digest in (meta['hashes']|meta['logs']).items():assert sha(name)==digest,name
    assert set(meta['versions'])==set(profiles())==set(manifest['programs'])
    for name,v in manifest['programs'].items():
        assert all(v[x] for x in ('release','tag','build','documentation','doc_sha256','sha256','archive_sha256','observed'))
        assert meta['versions'][name]==v['version_output'],name
    assert set(meta['inputs'])==set(FILES)
    jobs=[(n,c) for n in profiles() for c in FILES]
    auxiliary=audit_sources(manifest,jobs,meta)
    if data is not None:
        from run import fixtures
        assert fixtures(data)==meta['inputs']
    def check(row,name,case,index):
        return validate(row,name,case,index,meta['inputs'],profiles())
    ready=[]
    summary={name:{} for name in profiles()}
    probes=load_rows('probes.jsonl')
    assert len(probes)==len(jobs)
    for row,(name,case) in zip(probes,jobs):
        reason=check(row,name,case,-1)
        if reason=='match':ready.append((name,case))
        else:summary[name][case]=dict(result=reason,exit=row['exit'],bytes=row['stdout']['bytes'],error_bytes=row['stderr']['bytes'])
    assert all(('rjaq',case) in ready for case in FILES)
    samples=iter(load_rows('samples.jsonl'))
    rng=random.Random(SEED)
    batches={job:[] for job in ready}
    for index in range(6):
        rng.shuffle(ready)
        for name,case in ready:
            row=next(samples)
            batches[name,case].append((check(row,name,case,index),row))
    assert next(samples,None) is None
    n=0
    for (name,case),batch in batches.items():
        if not all(label=='match' for label,row in batch):
            summary[name][case]=dict(result='unstable',outcomes=[label for label,row in batch])
            continue
        measured=[row for label,row in batch[1:]]
        stats={key:median(row[key] for row in measured) for key in ('wall_ns','peak_kib','block_in','block_out')}
        summary[name][case]=dict(result='match',**stats)
        n+=1
    return dict(tools=len(summary),probes=len(probes),eligible=len(ready),measured=5*len(ready),
                warmups=len(ready),accepted=n,actual_timer=timer_checks,auxiliary=auxiliary,summary=summary)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,help='also recheck inputs and expected outputs')
    print(json.dumps(verify(parser.parse_args().data),indent=2))
