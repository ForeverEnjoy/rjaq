"""Build the internal JSONL replay on fresh exported sources using the pinned Rattle actions."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = '5a6030652929b97d27223337f1c63b91ac1adf25'
TREE = 'b83775c96f0a83766fc1f4782d33d88521d5fe15'
DEPS = ['core', 'os', 'access', 'global', 'alloc', 'heap', 'std']
TARGET = 'jsonl_worker_adapter'


def sha(path):
    h = hashlib.sha256()
    if path.is_dir():
        for child in sorted(path.rglob('*')):
            if child.is_file():
                h.update(f'{sha(child)}  {child.relative_to(path)}\n'.encode())
        return h.hexdigest()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError(('expected one occurrence', before))
    return text.replace(before, after)


def prepare(repo, flavor, src, patch):
    tree = subprocess.check_output(['git', '-C', repo, 'rev-parse', BASE+'^{tree}'], text=True).strip()
    if tree != TREE:
        raise ValueError(tree)
    data = subprocess.check_output(['git', '-C', repo, 'archive', BASE, 'src', 'proofs',
                                    'tests/jsonl_worker_adapter.rt'])
    subprocess.run(['tar', '-x', '-C', src], input=data, check=True)
    before = {f: (src / f).read_text() for f in ('src/parallel.rt', 'src/parallel/worker.rt',
                                                'src/json/ranges.rt')}
    files = before.copy()
    if flavor in ('paired', 'count'):
        files['src/parallel.rt'] = replace(files['src/parallel.rt'], '    if mode == "late" {',
            '''    if mode == "one" {
        request.batch = 1;
    } else if mode == "late" {''')
    if flavor == 'count':
        sys.path.insert(0, str(HERE))
        from instrument import instrument
        instrument(files, replace)
    changes = []
    for name, text in files.items():
        if text != before[name]:
            changes.extend(difflib.unified_diff(before[name].splitlines(True), text.splitlines(True),
                                               'a/'+name, 'b/'+name))
            (src / name).write_text(text)
    patch.write_text(''.join(changes))


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('repo', type=Path)
    arg.add_argument('execroot', type=Path)
    arg.add_argument('flavor', choices=['stock', 'paired', 'count'])
    arg.add_argument('--out', type=Path, required=True)
    arg.add_argument('--threads', type=int, default=4)
    arg.add_argument('--configuration', default='k8-fastbuild')
    arg.add_argument('--dev', action='store_true', help='quick source check, excluded from measurements')
    a = arg.parse_args()
    result = a.out.resolve()
    result.mkdir(exist_ok=True, parents=True)
    label = a.flavor + ('-dev' if a.dev else '')
    prefix = result / label
    patch = result / (label + '.patch')
    execroot = a.execroot.resolve()
    base = execroot / 'bazel-out' / a.configuration / 'bin/external/rattle+'
    compiler, lib, logic = base / 'rattle', base / 'library', base / 'bazel'
    paths = dict(line.split('\t') for line in (HERE / 'logic.tsv').read_text().splitlines())
    env = dict(os.environ, GLIBC_TUNABLES='glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000')
    record = dict(base=BASE, tree=TREE, flavor=a.flavor, dev=a.dev, compiler=sha(compiler),
                  threads=a.threads, steps={}, dependencies={})

    def track(p):
        rel = str(p.relative_to(base))
        if rel not in record['dependencies']:
            record['dependencies'][rel] = sha(p)
        return str(p)

    def logical(name):
        hashes = logic / (name + '.hashes')
        flags = ['--logic-hashes', track(hashes)]
        for line in hashes.read_text().splitlines():
            key = line.split()[0]
            flags += ['--logic', key + '=' + str(execroot / 'external' / paths[key])]
        return flags + ['--checked-logic', track(logic / ('checked_' + name))]

    def dep(k, ext):
        return track(lib / k / (k + '.' + ext))

    def deps(keys, ext, flag):
        return [arg for key in keys for arg in (flag, dep(key, ext) if key != 'rjaq' else test+'.'+ext)]

    def write():
        (result / (label+'.json')).write_text(json.dumps(record, indent=2)+'\n')

    with tempfile.TemporaryDirectory(dir=result, prefix=label+'-') as temp:
        src = Path(temp)
        prepare(a.repo.resolve(), a.flavor, src, patch)
        record.update(patch=sha(patch), sources={str(f.relative_to(src)):sha(f)
                      for f in sorted(src.rglob('*')) if f.is_file()})
        test = 'rjaq.tests'
        code = 'src/main.rt'
        launcher = 'tests/jsonl_worker_adapter.rt'
        core = ['core', 'std']
        app = ['core', 'rjaq', 'std']
        def run(key, step, dest, args, worker=False, extra=()):
            who = ['--crate-name', 'rjaq', *extra, '--tests'] if worker else ['--crate-name', TARGET]
            cmd = [str(compiler), step, *who, '--threads', str(a.threads), '--output', dest, *args]
            log = result / (label+'-'+key+'.log')
            print(time.strftime('%T'), label, key, flush=True)
            start = time.monotonic()
            with log.open('wb') as output:
                proc = subprocess.run(cmd, cwd=src, env=env, stdout=output, stderr=subprocess.STDOUT)
            record['steps'][key] = dict(status=proc.returncode, log_sha256=sha(log),
                command=[s.replace(str(execroot), '$EXECROOT') for s in cmd],
                elapsed=round(time.monotonic()-start, 3))
            if proc.returncode:
                write()
                print(log.read_text()[:3200], flush=True)
                raise SystemExit(proc.returncode)
            record['steps'][key]['sha256'] = sha(src / dest)
            write()

        interfaces = deps(core, 'rti', '--interface') + deps(core, 'rtc', '--codegen-interface')
        run('interface', 'interface', test+'.rti', interfaces + ['--codegen-output', test+'.rtc', code], True)
        run('bodies', 'bodies', test+'.rtb', interfaces + ['--export-output', test+'.rtg', code], True)
        own = deps(app, 'rti', '--interface')
        run('adapter-bodies', 'bodies', TARGET+'.rtb',
            own + deps(app, 'rtc', '--codegen-interface') + ['--export-output', TARGET+'.rtg', launcher])
        binary = TARGET+'.verdict'
        if a.dev:
            run('build', 'build', binary, ['--unproved', '-O3', *[key+'='+dep(key,'rti') for key in DEPS],
                'rjaq='+test+'.rti', TARGET+'='+launcher+',core,rjaq,std'])
        else:
            std_contracts = deps(DEPS, 'contracts', '--contracts')
            standalone = logical('logic') + interfaces + std_contracts
            proved = ['--contracts', test+'.contracts']
            run('contracts', 'contracts', test+'.contracts', standalone + ['--untracked', code], True,
                ['--library-crates', ','.join(DEPS)])
            run('adapter-theorem', 'theorem', TARGET+'.theorem',
                logical('logic') + own + std_contracts + proved + ['--untracked', launcher])
            run('linked-theorem', 'theorem', test+'.linked-theorem', standalone + proved +
                ['--antt', 'Invariants.antt=proofs/Invariants.antt', '--antt', 'Lib.antt=proofs/Lib.antt',
                 '--untracked', code], True)
            run('verdict', 'verdict', binary, logical('linux_logic') + deps(DEPS, 'rtb', '--bodies') +
                ['--bodies', test+'.rtb', '--bodies', TARGET+'.rtb'] +
                [dep(k, 'theorem') for k in DEPS] + [test+'.linked-theorem', TARGET+'.theorem'])
        (src/binary).replace(prefix)
        record['sha256'] = sha(prefix)
        write()
        print(time.strftime('%T'), label, record['sha256'], flush=True)


if __name__ == '__main__':
    main()
