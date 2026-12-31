"""Run counter observations and exact replay controls separately from timing."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import BASE, ENV, NAMES, WINDOW, WORKERS, argv, digest, identities, parse, require, write


def run(program, args, root):
    return subprocess.run([str(program), *args], cwd=root, env=dict(ENV, HOME=str(root), TMPDIR=str(root)),
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=45)


def streams(child):
    return dict(status=child.returncode, stdout=digest(child.stdout),
                stderr=child.stderr.decode(), stderr_sha256=digest(child.stderr)['sha256'])


def stream_oracle(output, code=0, stderr=b''):
    return dict(status=code, stdout=digest(output), stderr=stderr.decode(),
                stderr_sha256=digest(stderr)['sha256'])


def parse_stats(path):
    stats = {}
    for line in path.read_text().splitlines():
        k,v = line.split()
        require(k not in stats, k, 'duplicate counter')
        stats[k] = int(v) if v.isdigit() else {'true':True, 'false':False}.get(v,v)
    return stats


def instrument(paths, root, args, n, b, window=WINDOW, waiting=WINDOW, hold=False):
    side = root/'observed.tsv'
    side.unlink(missing_ok=True)
    cmd = ['hold' if hold else 'measure', str(n), str(b), str(window), str(waiting), side.name, *args]
    child = run(paths['count'], cmd, root)
    require(side.is_file(), cmd, child.returncode, child.stderr[:300])
    return dict(args=cmd, result=streams(child), stats=parse_stats(side))


STOCK = ['started','joined','active','scheduled','evaluated','committed','offset','peak_slots',
         'peak_reply','full','fallback']


def baseline(paths, root, specs):
    rows=[]
    for case in NAMES:
        spec=specs[case]
        expected=stream_oracle((root/spec['output']['path']).read_bytes())
        for label,n in [('stable',0), ('current',0), ('stock',0),
                        *[('stock', w) for w in WORKERS], *[('paired', w) for w in WORKERS]]:
            args=argv(spec)
            stats={}
            if label in ('stock','paired'):
                args=['probe',str(n),*args]
            child=run(paths[label],args,root)
            if args[0]=='probe':
                fields=child.stderr.decode().split()
                require(len(fields)==len(STOCK) and fields[-1] in ('true','false'), label,fields)
                stats=dict(zip(STOCK,[*map(int,fields[:-1]),fields[-1]=='true']))
                require(child.stderr==(' '.join(fields)+'\n').encode(),label,'unexpected stderr')
            result=streams(child)
            require(result['status']==0 and result['stdout']==expected['stdout']
                    and (stats or not result['stderr']), label,case,'reference')
            rows.append(dict(case=case,program=label,workers=n,args=args,result=result,stats=stats))
    return rows


def values(stats, expected, *where):
    for k,v in expected.items():
        require(type(stats[k]) is type(v) and stats[k]==v, *where,k,stats[k],v)


def memory(c, window, waiting, *where):
    # These are charges at a single observed event. Never add independent peaks.
    require(all(type(v) is int and v >= 0 for k,v in c.items()
                if k not in ('late','resume','later')), *where,'nonpositive counter')
    require(c['window_cap']==window and c['span_peak']<=c['held_peak']<=window
            and c['pending_payload_peak']<=c['span_peak'], *where,'window')
    require(c['replies_peak']<=waiting and c['peak_reply']<=c['replies_peak'], *where,'reply budget')
    require(c['copies_total']>=c['total_payload'] and c['copies_peak']<=c['copies_total'],
            *where,'copy capacity')
    require(c['replies_peak']<=c['replies_total'] and c['queue_cap']>=c['pending_peak']*c['range_size'],
            *where,'metadata')
    parts=['copies','inputs','outputs','replies','queue']
    require(c['retained_peak']==window+sum(c['at_peak_'+k] for k in parts),*where,'peak attribution')
    for part in parts[:-1]:
        require(c['at_peak_'+part]<=c[part+'_peak'],*where,part,'peak bound')
    require(c['at_peak_queue']<=c['queue_cap'] and c['payload_peak']<=c['copies_peak']+c['replies_peak'],
            *where,'owned payload')
    if c['resume'] in ('none', 'window'):
        for part in parts[:-1]:
            require(c['cancelled_'+part]==0,*where,part,'unsettled charges')
    require(c['joined']==c['started'] and c['evaluated']<=c['scheduled']
            and c['committed']<=c['evaluated'], *where,'worker completion')


def ordinary_oracle(root, specs, case, n, b):
    # Only the four generated LF-terminated workloads permit this independent
    # calculation from row lengths. The replay always uses JsonRanges::next.
    data = (root/specs[case]['input']['path']).read_bytes()
    raw = data.splitlines(keepends=True)
    limit = len(raw)//2 if case=='outlier' else len(raw)
    require(len(raw)==32768 and all(len(r)<=WINDOW for r in raw[:limit]),case,'corpus')
    if limit<len(raw):
        require(len(raw[limit])>WINDOW,case,'oversized row')
    ends = [0]
    position = 0
    selected=[]
    payload=[0]
    for i,row in enumerate(raw[:limit]):
        require(row.endswith(b'\n'),case,i,'line terminator')
        position+=len(row)
        ends.append(position-1)
        payload.append(payload[-1]+len(row)-1)
        if case!='sparse' or i%32==0:
            selected.append(f'{i%31+1}\n'.encode())
    sent=limit//b
    pending=n*b
    highs = range(b,limit+1,b)
    spans=[ends[i]-ends[max(i-pending,0)] for i in highs]
    widths=[payload[i]-payload[max(i-pending,0)] for i in highs]
    require(max(spans)<=WINDOW,case,'unexpected fallback')
    reply_count = max(1,b//32) if case=='sparse' else b
    return dict(started=n,joined=n,active=n,scheduled=limit,evaluated=limit,committed=limit,
                offset=ends[-1],peak_slots=n,peak_reply=21*reply_count,full=sent-n+1,late=False,
                sends=sent,batch_peak=b,first_count=b,first_span=ends[b],first_payload=payload[b],
                first_cap=payload[b],first_slots=max(4,b)*32,pending_payload=0,pending_peak=pending,
                pending_payload_peak=max(widths),gap_peak=max(s-w for s,w in zip(spans,widths)),
                span_peak=max(spans),held_peak=WINDOW,next_start=0,next_end=0,
                total_payload=payload[-1],emitted=len(selected),emitted_bytes=sum(map(len,selected)),
                window_cap=WINDOW,queue_cap=max(4,pending)*40,copies_total=payload[-1],
                replies_total=len(selected)*21,resume='window' if case=='outlier' else 'none',
                later='none',range_size=40,row_size=32,record_size=40)


def validate_probes(probes, specs, data):
    base=probes['baseline']
    labels=[('stable',0),('current',0),('stock',0),*[('stock',n) for n in WORKERS],
            *[('paired',n) for n in WORKERS]]
    require([(r['case'],r['program'],r['workers']) for r in base]==
            [(name,p,n) for name in NAMES for p,n in labels], 'missing stock probe')
    stock={}
    for row in base:
        case,n,p=row['case'],row['workers'],row['program']
        cmd=argv(specs[case])
        output=(data/specs[case]['output']['path']).read_bytes()
        err=b''
        if p in ('stock','paired'):
            cmd=['probe',str(n),*cmd]
            if not n:
                expected={k:0 for k in STOCK}
                expected['fallback']=False
            else:
                expected=ordinary_oracle(data,specs,case,n,64)
                expected={k:expected.get(k,case=='outlier') for k in STOCK}
            require(row['stats']==expected,row,expected)
            err=(' '.join(str(expected[k]).lower() for k in STOCK)+'\n').encode()
            if p=='stock':
                stock[case,n]=expected
        require(row['args']==cmd and row['result']==stream_oracle(output,stderr=err),p,n,case)
    measured=probes['observed']
    require([(x['case'],x['workers'],x['batch']) for x in measured]==
            [(name,n,b) for b in (64,1) for name in NAMES for n in WORKERS], 'missing count probe')
    for row in measured:
        case,n,b,c=row['case'],row['workers'],row['batch'],row['stats']
        expected=ordinary_oracle(data,specs,case,n,b)
        values(c,expected,case,n,b)
        memory(c,WINDOW,WINDOW,case,n,b)
        cmd=['measure',str(n),str(b),str(WINDOW),str(WINDOW),'observed.tsv',*argv(specs[case])]
        output=(data/specs[case]['output']['path']).read_bytes()
        require(row['args']==cmd and row['result']==stream_oracle(output),case,n,b,'streams')
        if b==64:
            for k,v in stock[case,n].items():
                require(v==(c['resume']!='none' if k=='fallback' else c[k]),case,n,k,'stock mismatch')
        require(c['copies_peak']<=c['pending_payload_peak'],case,n,b,'row backing')


def control_cases():
    gaps=b'{"n":1}\n{"n":2}\n{"n":3}\n'
    out=b'1\n2\n3\n'
    for name,b,window,waiting,counts in [
        ('fit',2,15,WINDOW,dict(first_count=2,first_span=15,first_payload=14,first_cap=16,
                                 gap_peak=1,sends=2,committed=3,offset=23,resume='none')),
        ('short',2,14,WINDOW,dict(first_count=1,first_span=7,first_payload=7,first_cap=8,
                                  sends=1,committed=1,offset=7,resume='window')),
        ('count',2,23,WINDOW,dict(first_count=2,pending_peak=2,sends=2,committed=3,
                                  offset=23,resume='none')),
        ('one',1,23,WINDOW,dict(first_count=1,pending_peak=1,sends=3,committed=3,
                                offset=23,resume='none')),
        ('oversized',2,6,WINDOW,dict(scheduled=0,active=0,sends=0,committed=0,offset=0,resume='window')),
        ('reply-fit',3,32,42,dict(committed=2,offset=15,peak_reply=42,resume='budget')),
        ('reply-short',3,32,41,dict(committed=1,offset=7,peak_reply=21,resume='budget')),
    ]:
        yield name,gaps,out,1,b,window,waiting,False,0,counts
    large=b'{"n":1}\n{"n":"'+b'A'*4096+b'"}\n{"n":3}\n'
    output=b'1\n"'+b'A'*4096+b'"\n3\n'
    yield 'oversized-reply',large,output,1,3,8192,64,False,0,dict(
        committed=1,offset=7,peak_reply=21,resume='budget')
    broken=b'{"n":1}\n{"n":2,"tail":[1,]}\n{"n":3}\n'
    yield 'malformed',broken,b'1\n',1,64,128,WINDOW,False,5,dict(
        scheduled=1,committed=1,offset=7,resume='window')
    for b in (3,64):
        for kind in ('success','middle','competing'):
            rows=[b'{"n":'+str(i+1).encode()+b'}\n' for i in range(2*b)]
            good=2*b if kind=='success' else b//2
            if kind!='success':
                rows[good]=b'4\n'
            if kind=='competing':
                rows[b]=b'8\n'
            data=b''.join(rows)
            output=b''.join(str(i+1).encode()+b'\n' for i in range(good))
            end=sum(map(len,rows[:good]))-1
            expected=dict(sends=2,first_count=b,batch_peak=b,scheduled=2*b,active=2,late=True,
                          committed=good,emitted=good,offset=end,
                          resume='none' if kind=='success' else 'evaluation',
                          later='evaluation' if kind=='competing' else 'none',
                          next_start=0 if kind=='success' else end+1,
                          next_end=0 if kind=='success' else end+2)
            yield f'held-{kind}-{b}',data,output,2,b,WINDOW,WINDOW,True,0 if kind=='success' else 5,expected


def queue_cases():
    for count,window,n,stop in [(3,15,2,'serial'),(3,14,1,'serial'),(2,23,2,'full'),
                                (1,23,1,'full'),(3,6,0,'serial'),(4,25,3,'end')]:
        span=8*n-1 if n else 0
        trace=''.join(f'ready {i+1} {8*i} {8*i+7}\n' for i in range(n))
        trace+=f'{stop}\nbytes {window} {160 if n else 0} {min(24,window)} {n} {span}\n'
        yield ['queue',str(count),str(window),'gaps.jsonl'],trace


def control_args(name):
    return ['-c','--json-errors','.n',name+'.jsonl']


def controls(paths, work):
    (work/'gaps.jsonl').write_bytes(next(control_cases())[1])
    queue=[]
    for args,want in queue_cases():
        child=run(paths['count'],args,work)
        require(child.returncode==0 and not child.stderr and child.stdout==want.encode(),args,child,want)
        queue.append(dict(args=args,stdout=child.stdout.decode(),result=streams(child)))
    trials=[]
    for name,raw,out,n,b,window,waiting,hold,code,expected in control_cases():
        cmd=control_args(name)
        (work/cmd[-1]).write_bytes(raw)
        refs={}
        for target in ('stable','current','stock'):
            args=(['run','0'] if target=='stock' else [])+cmd
            child=run(paths[target],args,work)
            require(child.stdout==out and child.returncode==code,name,target,child.stderr[:300])
            refs[target]=dict(args=args,result=streams(child))
        result=instrument(paths,work,cmd,n,b,window,waiting,hold)
        trials.append(dict(name=name,input=digest(raw),references=refs,**result))
    return dict(queue=queue, controls=trials)


def validate_controls(observed):
    require(len(observed['queue'])==len(list(queue_cases())), 'queue count')
    for (args,trace),row in zip(queue_cases(),observed['queue']):
        require(row==dict(args=args,stdout=trace,result=stream_oracle(trace.encode())),args)
    require(len(observed['controls'])==len(list(control_cases())), 'control count')
    for case,row in zip(control_cases(),observed['controls']):
        name,raw,out,n,b,window,waiting,hold,code,expected=case
        cmd=control_args(name)
        want=['hold' if hold else 'measure',str(n),str(b),str(window),str(waiting),'observed.tsv',*cmd]
        require(row['name']==name and row['input']==digest(raw) and row['args']==want,name,'fixture')
        result=row['result']
        for target in ('stable','current','stock'):
            args=(['run','0'] if target=='stock' else [])+cmd
            require(row['references'][target]==dict(args=args,result=result),name,target,'serial mismatch')
        require(result==stream_oracle(out,code,result['stderr'].encode()),name,'recorded output')
        if not code:
            require(not result['stderr'],name,'diagnostics')
        else:
            diag=json.loads(result['stderr'])
            required=dict(kind='diagnostic',file=cmd[-1],status=5)
            if name=='malformed':
                required.update(category='input',code='invalid_input',line=2,byte=17,
                                message='input starting at line 2: expected JSON value at byte 17')
            else:
                required.update(category='evaluation',message='cannot index 4 with "n"')
            require(diag==required,name,'diagnostic',diag)
        c=row['stats']
        values(c,dict(expected,started=n,joined=n),name)
        memory(c,window,waiting,name)
        require(c['peak_reply']<=waiting//n and c['batch_peak']<=b and c['pending_peak']<=n*b,
                name,'bounds')


def main():
    paths,data,out,specs=parse('checks')
    ids=identities(paths)
    with tempfile.TemporaryDirectory() as directory:
        work=Path(directory)
        for fixture in data.iterdir():
            if fixture.is_file():
                (work/fixture.name).symlink_to(fixture)
        stock=baseline(paths,work,specs)
        print('stock and paired probes complete',flush=True)
        observed=[]
        for b in (64,1):
            for case in NAMES:
                for n in WORKERS:
                    row=instrument(paths,work,argv(specs[case]),n,b)
                    observed.append(dict(case=case,workers=n,batch=b,**row))
                print('observed',b,case,flush=True)
        probes=dict(base=BASE,sha256=ids,baseline=stock,observed=observed)
        validate_probes(probes,specs,data)
        write(out/'probes.json',probes)
        controls_data=dict(base=BASE,sha256=ids,**controls(paths,work))
        validate_controls(controls_data)
        write(out/'controls.json',controls_data)
    require(ids==identities(paths),'binary drift')
    print('PASS',len(stock),'baseline runs,',len(observed),'counter runs,',len(controls_data['queue']),
          'queue probes and',len(controls_data['controls']),'serial equivalence controls')


if __name__=='__main__':
    main()
