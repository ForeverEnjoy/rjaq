"""Audit a #712 evidence directory offline. Python standard library only."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import BASE, LATENCY, NAMES, RELEASE, SEED, identity, key, read, require, sha, summarize
from checks import validate_controls, validate_probes
import cases


def proof_artifacts(root, ids):
    verified={}
    patches=read(root/'patches.json')
    require(set(patches)=={'paired','count'}, 'patch labels')
    for name in patches:
        p=read(root/(name+'.json'))
        verified[name]=p
        require(p['flavor']==name and not p['dev'] and p['base']==BASE and
                p['tree']=='b83775c96f0a83766fc1f4782d33d88521d5fe15',name,'source')
        require(p['patch']==sha(patches[name].encode()),name,'patch identity')
        steps=p['steps']
        require(list(steps)==['interface','bodies','adapter-bodies','contracts','adapter-theorem',
                              'linked-theorem','verdict'],name,'proof steps')
        for action,row in steps.items():
            cmd=row['command']
            require(row['status']==0 and row['elapsed']>=0, name,action,'exit')
            require(not set(cmd)&{'--only','--trial','--no-callees','--unproved','--unproved-module'},
                    name,action,'narrowed proof')
            require(cmd[1]==action.split('-')[-1],name,action,'action type')
            for k in ('sha256','log_sha256'):
                require(len(bytes.fromhex(row[k]))==32,name,action,k)
            if action=='linked-theorem':
                require('--tests' in cmd and cmd.count('--contracts')==8 and cmd.count('--antt')==2,
                        name,action,'proof inputs')
            if action=='verdict':
                require(cmd.count('--bodies')==9 and 'rjaq.tests.linked-theorem' in cmd and
                        'jsonl_worker_adapter.theorem' in cmd,name,'linked verdict')
        require(ids[name]==p['sha256']==steps['verdict']['sha256'], name,'verdict mismatch')
    a,b=verified['paired'],verified['count']
    for k in ['compiler','dependencies','threads']:
        require(a[k]==b[k],k,'different builds')
    for step in a['steps']:
        require(a['steps'][step]['command']==b['steps'][step]['command'],step,'build method')
    require(a['sources'].keys()==b['sources'].keys(),'source inventory')
    require({k for k,v in a['sources'].items() if b['sources'][k]!=v}==
            {'src/parallel.rt','src/parallel/worker.rt','src/json/ranges.rt'}, 'probe scope')
    additions=[line[1:] for line in patches['paired'].splitlines()
               if line.startswith('+') and not line.startswith('+++')]
    require(additions==['    if mode == "one" {','        request.batch = 1;',
                        '    } else if mode == "late" {'],'paired scope')
    require([line[1:] for line in patches['paired'].splitlines()
            if line.startswith('-') and not line.startswith('---')]==['    if mode == "late" {'],
            'paired removal')


def table(specs, summary, observed):
    columns=('case','program','workers','batch','wall_ms','first_ms','cpu_ms','effective_cores',
             'rows_per_s','outputs_per_s','mib_per_s','rss_kib','min_ms','max_ms','max_rss_kib',
             'sends','active','scheduled','evaluated','committed','emitted','resume','span_peak',
             'held_peak','window_cap','copies_peak','replies_peak','queue_cap','retained_peak')
    output=['\t'.join(columns)]
    stats={(x['case'],x['workers'],x['batch']):x['stats'] for x in observed}
    for name in specs:
        endpoints=[('stable',0,0),('current',0,0),('stock',0,0)]
        for n in (1,2,4,8):
            endpoints.extend([('stock',n,64),('paired',n,64),('paired',n,1)])
        for program,n,b in endpoints:
            m=summary[key(dict(case=name,program=program,workers=n,batch=b))]
            v=[name,program,n,b,round(m['wall_ns']/1e6,4),round(m['first_ns']/1e6,4),
               round(m['cpu_us']/1000,4),round(m['cpu_cores'],4),round(m['rows_per_s'],2),
               round(m['outputs_per_s'],2),round(m['mib_per_s'],3),m['rss_kib'],
               round(m['min_wall_ns']/1e6,4),round(m['max_wall_ns']/1e6,4),m['max_rss_kib']]
            # Separate counter executable, associated with the paired setting.
            c=stats[name,n,b] if program=='paired' else {}
            v.extend(c.get(k,'-') for k in columns[len(v):])
            output.append('\t'.join(map(str,v)))
    return '\n'.join(output)+'\n'



def readme_tables(summary, probes):
    stats={(row['case'],row['workers'],row['batch']):row['stats'] for row in probes}
    baseline=[]
    paired=[]
    for case in NAMES:
        def metric(program,n,b):
            return summary[f'{case}.{program}.{n}.{b}']
        medians=[metric('stable',0,0),metric('current',0,0),metric('stock',0,0)]
        medians.extend(metric('stock',n,64) for n in (1,2,4,8))
        baseline.append('| '+case+' | '+' | '.join(f"{x['wall_ns']/1e6:.3f}" for x in medians)+' |')
        for n in (1,2,4,8):
            pair=[metric('paired',n,b) for b in (64,1)]
            columns=[case,str(n)]
            for k,scale in [('wall_ns',1e6),('first_ns',1e6),('cpu_us',1000)]:
                columns.append(' / '.join(f'{x[k]/scale:.3f}' for x in pair))
            for k in ('rss_kib','rows_per_s'):
                columns.append(' / '.join(f'{x[k]:.0f}' for x in pair))
            columns.append(' / '.join(str(stats[case,n,b]['retained_peak']) for b in (64,1)))
            paired.append('| '+' | '.join(columns)+' |')
    return '\n'.join(baseline),'\n'.join(paired)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path,nargs='?',default=HERE/'results')
    cli.add_argument('--repo',type=Path,help='also reconstruct both source exports and patches locally')
    cli.add_argument('--proofs',type=Path,help='copy a fresh run’s build records alongside its samples')
    cli.add_argument('--write-table',action='store_true')
    args=cli.parse_args()
    root=args.directory
    if args.proofs:
        patches={}
        for label in ('paired','count'):
            patches[label]=(args.proofs/(label+'.patch')).read_text()
            (root/(label+'.json')).write_bytes((args.proofs/(label+'.json')).read_bytes())
        (root/'patches.json').write_text(json.dumps(patches,indent=2)+'\n')
    probes,controls,timing=[read(root/(k+'.json')) for k in ('probes','controls','timing')]
    require(probes['base']==controls['base']==timing['base']==BASE,'commit')
    ids=probes['sha256']
    require(controls['sha256']==ids and ids['stable']==RELEASE,'references')
    for k in ('stable','current','stock','paired'):
        require(timing['sha256'][k]==ids[k],k,'timed executable drift')
    require(timing['seed']==SEED and timing['sha256']['latency']==LATENCY,'observer')
    require(len(set(ids.values()))==5 and all(len(bytes.fromhex(v))==32 for v in ids.values()),
            'executables')
    host=timing['platform']
    require(len(set(host['logical']))==len({tuple(i) for i in host['package_core']})==8,'CPU affinity')
    proof_artifacts(root,ids)
    if args.repo:
        from build import prepare
        recorded=read(root/'patches.json')
        for label in ('paired','count'):
            with tempfile.TemporaryDirectory() as tmp:
                source=Path(tmp)/'src-tree'
                source.mkdir()
                patch=Path(tmp)/'patch'
                prepare(args.repo.resolve(),label,source,patch)
                actual={str(p.relative_to(source)):identity(p) for p in source.rglob('*') if p.is_file()}
                require(patch.read_text()==recorded[label] and actual==read(root/(label+'.json'))['sources'],
                        label,'source mismatch')
    require(identity(root/'samples.jsonl')==timing['samples_sha256'],'raw timing digest')
    samples=[json.loads(line) for line in (root/'samples.jsonl').read_text().splitlines()]
    with tempfile.TemporaryDirectory() as tmp:
        data=Path(tmp)
        manifest=cases.generate(data)
        specs={name:manifest[name] for name in NAMES}
        require(timing['spec']==specs,'fixture identity')
        validate_probes(probes,specs,data)
        validate_controls(controls)
    summary=summarize(samples,specs)
    require(summary==timing['summary'],'summary mismatch')
    if root.resolve()==(HERE/'results').resolve():
        for name in ('README.md','README.zh-CN.md'):
            text=(HERE/name).read_text()
            for block in readme_tables(summary,probes['observed']):
                require(text.count(block)==1,name,'published medians')
    report=table(specs,summary,probes['observed'])
    if args.write_table:
        (root/'summary.tsv').write_text(report)
    require((root/'summary.tsv').read_text()==report,'derived table')
    print('PASS 2 verdicts, 4 workloads, 44 baseline runs, 32 counter runs, 6 queue probes,')
    print('     15 controls, 360 observations, 60 warmups and 60 recomputed medians per metric')


if __name__=='__main__':
    main()
