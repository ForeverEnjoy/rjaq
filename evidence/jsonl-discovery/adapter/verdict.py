"""Replay the pinned executable theorem and verdict actions, using built library proofs."""
import argparse, hashlib, json, os, subprocess, tempfile, time
from pathlib import Path
root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('execroot',type=Path,help="Bazel execution root containing external/ and bazel-out/")
parser.add_argument('flavors',nargs='+',choices=['plain','count'])
parser.add_argument('--threads',type=int,default=4)
parser.add_argument('--configuration',default='k8-fastbuild')
args=parser.parse_args()
execroot=args.execroot.resolve()
rsrc=execroot/'external'
output=execroot/'bazel-out'/args.configuration/'bin/external/rattle+'
compiler=output/'rattle'
logic=output/'bazel'
lib=output/'library'
deps=['core','os','access','global','alloc','heap','std']
paths=dict(line.split('\t') for line in (root/'logic.tsv').read_text().splitlines())
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()
def logic_args(name):
    hashes=logic/(name+'.hashes')
    result=['--logic-hashes',str(hashes)]
    for line in hashes.read_text().splitlines():
        desc=line.split()[0]
        result+=['--logic',desc+'='+str(rsrc/paths[desc])]
    return result+['--checked-logic',str(logic/('checked_'+name))]
def inputs(flag,ext,dirs=deps):
    return [part for k in dirs for part in (flag,str(lib/k/(k+'.'+ext)))]
interfaces=inputs('--interface','rti',['core','std'])+inputs('--codegen-interface','rtc',['core','std'])
env={**os.environ,'GLIBC_TUNABLES':'glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000'}
for label in args.flavors:
    tree=root/'work'/label
    record=dict(flavor=label,compiler=digest(compiler),build=digest(root/label),patch=digest(root/(label+'.patch')),steps={},
                sources={str(p.relative_to(tree)):digest(p) for folder,ext in [('src','rt'),('proofs','antt')] for p in sorted((tree/folder).rglob('*.'+ext))})
    def run(step,out,params):
        log=root/(label+'-'+step+'.log')
        cmd=[str(compiler),step,'--crate-name','rjaq','--threads',str(args.threads),'--output',str(out)]+params
        print(time.strftime('%T'),label,step,flush=True)
        start=time.monotonic()
        with log.open('wb') as f:
            p=subprocess.run(cmd,cwd=tree,env=env,stdout=f,stderr=subprocess.STDOUT)
        record['steps'][step]=dict(command=cmd,elapsed=round(time.monotonic()-start,3),status=p.returncode,log_sha256=digest(log))
        (root/(label+'-verdict.json')).write_text(json.dumps(record,indent=2)+'\n')
        if p.returncode:
            print(log.read_text()[:2200],flush=True)
            raise SystemExit(p.returncode)
        record['steps'][step]['sha256']=digest(out)
    with tempfile.TemporaryDirectory(prefix='verify-',dir=tree) as d:
        d=Path(d)
        rtb=d/'rjaq.rtb'; theorem=d/'rjaq.theorem'; verdict=d/'rjaq.verdict'
        run('bodies',rtb,interfaces+['--export-output',str(d/'rjaq.rtg'),'src/main.rt'])
        run('theorem',theorem,logic_args('logic')+interfaces+inputs('--contracts','contracts')+
            ['--antt','Invariants.antt=proofs/Invariants.antt','--antt','Lib.antt=proofs/Lib.antt','--untracked','src/main.rt'])
        run('verdict',verdict,logic_args('linux_logic')+['-O3']+inputs('--bodies','rtb')+['--bodies',str(rtb)]+
            [str(lib/k/(k+'.theorem')) for k in deps]+[str(theorem)])
        result=root/(label+'.verdict')
        verdict.replace(result)
    record['verdict']=digest(result)
    record['equal']=(root/label).read_bytes()==result.read_bytes()
    (root/(label+'-verdict.json')).write_text(json.dumps(record,indent=2)+'\n')
    print(time.strftime('%T'),label,record['verdict'],'equal',record['equal'],flush=True)
