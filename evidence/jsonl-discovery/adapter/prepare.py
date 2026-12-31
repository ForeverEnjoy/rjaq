"""Build a fresh adapter source tree from the pinned production sources."""
from pathlib import Path
import difflib, subprocess, sys

root=Path(__file__).resolve().parent
source=Path(sys.argv[1]).resolve()
flavor=sys.argv[2]
if flavor not in ('plain','count'):
    raise SystemExit('expected plain or count')
pin='7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0'
tree=root/'work'/flavor
tree.mkdir(parents=True,exist_ok=True)
subprocess.run(['git','-C',str(source),'cat-file','-e',pin+'^{commit}'],check=True)
archive=subprocess.Popen(['git','-C',str(source),'archive',pin,'src','proofs'],stdout=subprocess.PIPE)
subprocess.run(['tar','-x','-C',str(tree)],stdin=archive.stdout,check=True)
if archive.wait(): raise SystemExit('could not export pinned source')
def replace(s, old, new):
    if s.count(old)!=1: raise AssertionError((old,s.count(old)))
    return s.replace(old,new)

diff=[]
def save(name,base,text):
    diff.extend(difflib.unified_diff(base.splitlines(True),text.splitlines(True),
            'a/'+name if base else '/dev/null','b/'+name))
    (tree/name).write_text(text)

p='src/main.rt'
base=(tree/p).read_text()
main=replace(base,'mod planner;','mod planner;\nmod probe;')
main=replace(main,'    let result = opts.parse().map_err(|e| (2, e)).and_then(|_| cli(&opts, &mut report, &mut serial_files));','''    let mut probe = probe::Request::parse(&mut opts);
    let result = cli(&opts, &mut report, &mut |program, opts, report| {
        report.category = "evaluation";
        probe.run(program, opts, &mut io::stdout().lock(), report)
    });
    probe.save();''')
save(p,base,main)
j='src/json.rt'; r='src/json/ranges.rt'
json0=(tree/j).read_text(); ranges0=(tree/r).read_text()
reader=json0+(root/'measure.rt').read_text()
ranges=ranges0+(root/'sample.rt').read_text()
probe=(root/'probe.rt').read_text()
if flavor=='plain':
    reader=reader.replace('// LOAD_COUNTS','let _ = counts;').replace('    // SAVE_COUNTS\n','').replace('// GET_COUNTS','let _ = counts;')
    ranges=ranges.replace('// GET_COUNTS','let _ = counts;')
    probe+='''
#[derive(Default, Drop)]
pub(crate) struct Counts {}
impl Counts {
    fn json(&self) -> String { "null".to_string() }
}
'''
else:
    from instrument import instrument
    reader,ranges,counts=instrument(reader,ranges,replace)
    probe+=counts
save('src/probe.rt','',probe)
save(j,json0,reader)
save(r,ranges0,ranges)
(root/(flavor+'.patch')).write_text(''.join(diff))
