"""Positive control only. Force Keep::All on a separate, temporary copy and verify the counters."""
from pathlib import Path
from collections import Counter
import difflib, hashlib, json, os, shutil, subprocess, sys, tempfile
root=Path(__file__).resolve().parent
fixtures=Path(sys.argv[1]).resolve()
lib=Path(os.environ['RATTLE_LIBRARY']).resolve()
rt=Path(os.environ['RATTLE_BIN']).resolve()
def sha(data):
    return hashlib.sha256(data).hexdigest()
def expected(data,trace):
    stat=Counter()
    def visit(value):
        stat['value_returns']+=1
        if isinstance(value,dict):
            stat['objects']+=1
            stat['key_strings']+=len(value)
            stat['key_bytes']+=sum(len(key.encode()) for key in value)
            for child in value.values(): visit(child)
        elif isinstance(value,list):
            stat['arrays']+=1
            stat['array_pushes']+=len(value)
            for child in value: visit(child)
        elif isinstance(value,str):
            stat['text_values']+=1
            stat['value_bytes']+=len(value.encode())
        elif type(value)==int: stat['ints']+=1
        elif type(value)==bool: stat['bools']+=1
        elif value is None: stat['literal_nulls']+=1
        else: raise ValueError('needs the four strict JSON corpora')
    for line in trace.splitlines():
        _,start,end=map(int,line.split())
        visit(json.loads(data[start:end]))
    stat['field_inserts']=stat['key_strings']
    stat['containers']=stat['objects']+stat['arrays']
    stat['materialized_values']=stat['key_strings']+stat['containers']+stat['text_values']
    stat['materialized_bytes']=stat['key_bytes']+stat['value_bytes']
    stat['inline_scalars']=stat['ints']+stat['bools']+stat['literal_nulls']
    return stat
with tempfile.TemporaryDirectory(prefix='calibration-',dir=root) as tmp:
    run=Path(tmp)
    for name in ('src','proofs'): shutil.copytree(root/'work/count'/name,run/name)
    path='src/json/ranges.rt'
    original=(run/path).read_text()
    marker='let result = r.next(false, Keep::Skip);'
    if original.count(marker)!=1: raise AssertionError('unexpected discovery source')
    altered=original.replace(marker,'let result = r.next(false, Keep::All);')
    patch=''.join(difflib.unified_diff(original.splitlines(True),altered.splitlines(True),'a/'+path,'b/'+path))
    (root/'all-control.patch').write_text(patch)
    (run/path).write_text(altered)
    deps=[f'{x}={lib}/{x}/{x}.rti' for x in 'core os access global alloc heap std'.split()]
    command=[str(rt),'build','--unproved','-O3','--threads','2','--crate-name','rjaq','--output','positive',*deps,'rjaq=src/main.rt,core,std']
    subprocess.run(command,check=True,cwd=run)
    result=dict(compiler=sha(rt.read_bytes()),command=command,control=sha((run/'positive').read_bytes()),
                counting=sha((root/'count').read_bytes()),patch=sha(patch.encode()),cases={})
    for case in ('small','discarded','nested','selected'):
        source=fixtures/(case+'.jsonl')
        data=source.read_bytes()
        trace=source.with_suffix('.tsv').read_bytes()
        want=expected(data,trace)
        check={}
        for mode,exe in [('skip',root/'count'),('all',run/'positive')]:
            actual=subprocess.run([exe,'discover',source,'524288',run/'stats.json',run/'offsets.tsv'],capture_output=True,timeout=60)
            report=json.loads((run/'stats.json').read_text())
            if actual.returncode or actual.stdout or actual.stderr or report['fallback']:
                raise AssertionError((case,mode,actual.returncode,actual.stderr))
            if (run/'offsets.tsv').read_bytes()!=trace: raise AssertionError((case,'offsets'))
            counters=report['discovery']
            if mode=='all':
                wrong={k:(v,counters[k]) for k,v in want.items() if counters[k]!=v}
                if wrong or counters['skip_returns']: raise AssertionError((case,wrong))
            elif counters['materialized_values'] or counters['materialized_bytes']:
                raise AssertionError((case,'expected discarded values'))
            check[mode]=counters
        result['cases'][case]={'input':sha(data),'offsets':sha(trace),'expected':want,**check}
        print(case,'Keep::All',want['materialized_values'],'values',want['materialized_bytes'],'bytes',flush=True)
    (root/'calibration.json').write_text(json.dumps(result,indent=2)+'\n')
