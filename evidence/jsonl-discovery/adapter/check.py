"""Check outputs, statuses, ready offsets, fallback and positive and negative reader counts."""
from collections import Counter
from pathlib import Path
import argparse, hashlib, json, subprocess, tempfile

root = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument('fixtures', type=Path, help='Directory containing files.json, .jsonl, .out, .tsv')
p.add_argument('--reference', type=Path, help='Serial CLI for exact stream and status comparison')
p.add_argument('--verdict', action='store_true', help='Test the theorem-linked executables')
p.add_argument('--plain',type=Path,help='Use this plain executable')
p.add_argument('--count',type=Path,help='Use this counting executable')
p.add_argument('--json', type=Path, default=root/'checks.json')
args = p.parse_args()
fixtures = args.fixtures.resolve()
identities = json.loads((fixtures/'files.json').read_text())
suffix = '.verdict' if args.verdict else ''
binaries = {k: root/(k+suffix) for k in ['plain','count']}
for key in binaries:
    override=getattr(args,key)
    if override: binaries[key]=override.resolve()
modes = ('discover','evaluate','serial')
regular = {'small','nested','discarded','selected'}
window = 524288

def digest(data):
    return hashlib.sha256(data).hexdigest()

def run(cmd):
    p = subprocess.run(cmd,capture_output=True,timeout=45)
    return p.returncode, p.stdout, p.stderr

def require(ok, *detail):
    if not ok:
        raise AssertionError(detail)

def calc_source(content, ranges):
    # Only the four strict JSON fixture sets have unique keys and no non-integer numbers.
    counts = Counter()
    def visit(x):
        counts['value_returns'] += 1
        if isinstance(x,dict):
            counts['objects'] += 1
            counts['quoted_keys'] += len(x)
            for child in x.values(): visit(child)
        elif isinstance(x,list):
            counts['arrays'] += 1
            for child in x: visit(child)
        elif isinstance(x,str): counts['strings'] += 1
        elif isinstance(x,bool): counts['bools'] += 1
        elif x is None: counts['literal_nulls'] += 1
        elif isinstance(x,int): counts['ints'] += 1
        else: raise AssertionError(type(x))
    for i,line in enumerate(ranges.splitlines(),1):
        num,start,end=map(int,line.split())
        require(num==i and 0<=start<end<=len(content),'fixture range',num,i,start,end)
        row=json.loads(content[start:end])
        visit(row)
        counts['rows'] += 1
        if isinstance(row['n'],str):
            counts['selected_texts'] += 1
            counts['selected_bytes'] += len(row['n'].encode())
        else:
            require(type(row['n'])==int,'unexpected selected type')
    return counts

def observe_counts(stats,expected):
    s = stats['discovery']
    for k in ['materialized_values','materialized_bytes','skip_string_bytes','number_prefix_bytes',
              'array_pushes','field_inserts','key_strings','text_values','containers']:
        require(s[k]==0,'unexpected discovery allocation or insertion',k,s)
    require(s['skip_returns']==s['value_returns'],'wrong discovery mode',s)
    if expected and stats['mode']!='serial':
        for key in ('value_returns','quoted_keys','bools','literal_nulls'):
            require(s[key]==expected[key],key,s,expected)
        require(s['skip_strings']==expected['quoted_keys']+expected['strings'],'quoted tokens',s,expected)
        require(s['skip_objects']==expected['objects'] and s['skip_arrays']==expected['arrays'],'container visits',s,expected)
        require(s['ints']==s['fast_ints']==s['skip_ints'] and s['ints']+s['skip_numbers']==expected['ints'],'number visits',s,expected)
        require(s['null_returns']==s['value_returns']-s['ints']-s['bools'],'null placeholders',s)
        require(s['inline_scalars']==s['skip_inline_scalars']==s['ints']+s['bools']+s['literal_nulls'],'inline count',s)
    if expected and stats['mode']=='evaluate':
        e=stats['evaluation']
        require(e['key_strings']==e['key_bytes']==e['objects']==e['field_inserts']==expected['rows'],'path envelope',e)
        require(e['materialized_values']==2*expected['rows']+expected['selected_texts'],'selected allocations',e)
        require(e['value_bytes']==expected['selected_bytes'] and e['materialized_bytes']==e['value_bytes']+e['key_bytes'],'selected bytes',e)
    if expected and stats['mode']=='serial':
        require(stats['serial']['value_bytes']==expected['selected_bytes'],'serial selected bytes',stats)
    for stage in ('discovery','evaluation','serial'):
        c=stats[stage]
        require(c['materialized_values']==sum(c[k] for k in ('key_strings','containers','text_values','byte_values','number_strings')),'materialized split',stage,c)
        require(c['value_returns']==sum(c[k] for k in ('null_returns','ints','bools','floats','containers','text_values','byte_values','number_strings','skip_byte_wrappers')),'return split',stage,c)

summary={'binaries':{k:digest(f.read_bytes()) for k,f in binaries.items()},'fixtures':{},'tests':[]}
if args.reference:
    args.reference=args.reference.resolve()
    summary['reference']=digest(args.reference.read_bytes())

def verify(folder,name,src,expected_out,trace,*,width=0,cap=window,stop=False,diag=None,counts=None):
    label=(name,cap,width)
    bad=diag is not None
    data=src.read_bytes()
    base=run([args.reference,'-c','--json-errors','.n',src]) if args.reference else None
    expected_code=5 if bad else 0
    if base:
        require(base[:2]==(expected_code,expected_out),label,'reference status/output',base[0],base[2][:250])
    history={}
    for tag,exe in binaries.items():
        for mode in modes:
            stats_file=folder/'report.json'; trace_file=folder/'rows.tsv'
            rc,out,err=run([exe,mode,src,str(cap),stats_file,trace_file,str(width)])
            stats=json.loads(stats_file.read_text())
            actual_trace=trace_file.read_bytes()
            spec=(name,tag,mode,cap,width)
            require(stats['input_bytes']==len(data) and stats['mode']==mode,spec,'stats')
            if mode=='discover':
                require((rc,out,err)==(42 if stop else 0,b'',b''),spec,'discovery streams',rc,err[:210])
            else:
                require(rc==expected_code and out==expected_out,spec,'status/output',rc,err[:210])
                if bad:
                    got=json.loads(err)
                    require(all(got.get(k)==v for k,v in diag.items()),spec,'error detail',got)
                else: require(not err,spec,'stderr',err[:210])
                if base: require(base==(rc,out,err),spec,'serial CLI mismatch')
            want_trace=b'' if mode=='serial' else trace
            require(actual_trace==want_trace,spec,'range trace',digest(actual_trace),digest(want_trace))
            require(stats['ready']==want_trace.count(b'\n'),spec,'ready count')
            prior=mode=='evaluate' and name=='precedence'
            require(stats['committed']==stats['ready']-int(prior),spec,'committed',stats)
            committed=want_trace.rstrip().split(b'\n',1)[0] if prior else want_trace.rstrip().split(b'\n')[-1]
            require(stats['committed_end']==(int(committed.split()[-1]) if committed else 0),spec,'resume offset',stats)
            require(stats['fallback']==(mode!='serial' and stop and not prior),spec,'fallback',stats)
            require(stats['evaluated']==(stats['committed'] if mode=='evaluate' else 0),spec,'evaluation count',stats)
            require(stats['serial_rows']==(0 if mode=='discover' else expected_out.count(b'\n')-stats['evaluated']),spec,'serial rows',stats)
            basic={k:v for k,v in stats.items() if k not in ('discovery','evaluation','serial')}
            if tag=='plain':
                history[mode]=basic
                require(all(stats[k] is None for k in ('discovery','evaluation','serial')),spec,'plain emitted counts')
            else:
                require(history[mode]==basic,spec,'path changed in count build')
                observe_counts(stats,counts)
                if mode=='discover': history['probe']=stats['discovery']
                if mode=='evaluate' and not prior:
                    require(stats['discovery']==history['probe'],spec,'discovery differs across stages')
                if mode=='evaluate' and name=='composite':
                    values={'materialized_bytes':43,'materialized_values':9,'number_strings':2,'key_strings':3,'containers':3,'array_pushes':6,'field_inserts':3}
                    require(all(stats['evaluation'][k]==v for k,v in values.items()),spec,'positive controls',stats['evaluation'])
                if mode=='discover' and name=='byte-wrapper':
                    require(stats['discovery']['skip_byte_wrappers']==1,spec,'byte wrapper')
            summary['tests'].append(dict(name=name,build=tag,mode=mode,stats=stats,code=rc,stdout_sha256=digest(out),
                                         stderr=err.decode(),offset_sha256=digest(actual_trace)))

with tempfile.TemporaryDirectory(prefix='probe-check-',dir=root) as tmp:
    folder=Path(tmp)
    for name in ('small','discarded','nested','selected','spacing','escape','empty','tail-error','outlier'):
        ref=identities[name]
        src=fixtures/(name+'.jsonl')
        data=src.read_bytes(); output=src.with_suffix('.out').read_bytes(); traces=src.with_suffix('.tsv').read_bytes()
        require(ref['input']==digest(data) and ref['output']==digest(output) and ref['ranges']==digest(traces),name,'fixture hash')
        counts=calc_source(data,traces) if name in regular else None
        summary['fixtures'][name]=dict(ref,source_counts=counts)
        stop=name in ('outlier','tail-error')
        trace=traces.splitlines(keepends=True)[0] if name=='outlier' else traces
        diag={'line':2,'byte':17,'code':'invalid_input'} if name=='tail-error' else None
        verify(folder,name,src,output,trace,stop=stop,diag=diag,counts=counts)
        if name in ('spacing','escape','tail-error'):
            for width in (1,2,3,7):
                verify(folder,name,src,output,trace,width=width,stop=stop,diag=diag)
        if name=='outlier':
            verify(folder,name,src,output,traces,cap=2*window)
            verify(folder,name,src,output,b'',cap=0,stop=True)
        print('checked',name,flush=True)
    tests={
        'composite':(b'{"n":{"s":"x\\uD83D\\uDE80","a":[1,2,true,null,12.50,123456789012345678901234567890]},"x":[null,false,1.5,42,"abc",{},[]]}\n',
                     b'{"s":"x\xf0\x9f\x9a\x80","a":[1,2,true,null,12.50,123456789012345678901234567890]}\n',None,None),
        'byte-wrapper':(b'{"n":"a","x":b"abc"}\n',b'"a"\n',None,None),
        'precedence':(b'{"n":1}\n[]\n{"n":2,"tail":[1,]}\n',b'1\n',b'1\t0\t7\n2\t8\t10\n',{'category':'evaluation','status':5}),
        'same-line-error':(b'{"n":1}  {"n":2,"tail":[1,]}\n',b'1\n',b'1\t0\t7\n',{'line':1,'byte':26,'code':'invalid_input'}),
    }
    for name,(data,out,trace,error) in tests.items():
        src=folder/(name+'.jsonl'); src.write_bytes(data)
        if trace is None: trace=f'1\t0\t{len(data)-1}\n'.encode()
        verify(folder,name,src,out,trace,stop=error is not None,diag=error)
        print('checked',name,flush=True)
summary['passed']=len(summary['tests'])
args.json.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print('PASS',summary['passed'])
