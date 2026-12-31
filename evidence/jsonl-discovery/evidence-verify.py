#!/usr/bin/env python3
"""Offline audit of the archived #711 evidence. Run python3 -IBS evidence-verify.py.

Requires the JSON records and adapter sources alongside this file. Only the
pinned fixture generator is run. This checks internal consistency of saved
observations. It cannot authenticate missing binaries or rerun the prover.
"""
import ast
import hashlib
import itertools
import json
import random
import re
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ADAPTER = ROOT / 'adapter'
CASES = ('small', 'discarded', 'nested', 'selected')
MODES = ('stable', 'current', 'serial', 'discover', 'evaluate')
PHASES = ('discovery', 'evaluation', 'serial')
BUILDS = ('plain', 'count')
WINDOW = 524288
ZERO = dict.fromkeys("""
    value_returns skip_returns null_returns literal_nulls ints fast_ints bools floats
    skip_ints skip_bools skip_floats skip_literal_nulls skip_numbers text_values
    byte_values skip_byte_wrappers number_strings objects arrays maps value_bytes
    quoted_keys key_strings key_bytes skip_strings skip_string_bytes skip_objects
    skip_arrays array_pushes field_inserts number_prefix_bytes inline_scalars
    skip_inline_scalars materialized_values materialized_bytes containers
""".split(), 0)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, *why):
    if not condition:
        raise ValueError(' '.join(map(str, why)))


def same(actual, expected, *where):
    if isinstance(actual, dict) and isinstance(expected, dict):
        require(actual.keys() == expected.keys(), *where, 'different keys', actual.keys() ^ expected.keys())
        for k, v in expected.items():
            same(actual[k], v, *where, k)
    elif isinstance(actual, list) and isinstance(expected, list):
        same(len(actual), len(expected), *where, 'length')
        for i, (a, b) in enumerate(zip(actual, expected)):
            same(a, b, *where, i)
    else:
        require(type(actual) is type(expected) and actual == expected, *where, actual, 'expected', expected)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON field')
    return obj


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def hashes(mapping):
    for k, v in mapping.items():
        require(re.fullmatch('[0-9a-f]{64}', v), 'invalid SHA-256', k)


def check_builds(ids, calibration):
    files = """README.md build.sh prepare.py instrument.py probe.rt measure.rt
        sample.rt verdict.py logic.tsv check.py calibrate.py generate.py
        plain.patch count.patch all-control.patch""".split()
    same(ids['base'], '7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0', 'base')
    bundle = ADAPTER / 'patches.json'
    packed = read(bundle) if bundle.exists() else {}
    if bundle.exists():
        same(set(packed), {k for k in files if k.endswith('.patch')}, 'patch names')
    sources = {}
    for name in files:
        disk = ADAPTER / ('run-readme.txt' if name == 'README.md' else name)
        if name in packed:
            sources[name] = packed[name].encode()
            if disk.exists():
                require(sources[name] == disk.read_bytes(), name, 'packed and loose copies differ')
        else:
            sources[name] = disk.read_bytes()
    same(ids['source_files'], {k: sha(v) for k, v in sources.items()}, 'adapter')
    patches = {k: v for k, v in sources.items() if k.endswith('.patch')}
    same(ids['source_files']['generate.py'],
         '51550b90aefc66a44522d636b9298505c269ffb074881938ece1b9587b4b99d4', 'generator')
    if (ROOT / 'generate.py').exists():
        same(sha((ROOT / 'generate.py').read_bytes()), ids['source_files']['generate.py'], 'generators')
    same(ids['checked_configurations'], 162, 'configuration count')
    same(set(ids['artifacts']), set(BUILDS), 'artifacts')
    sources = {}
    for build in BUILDS:
        proof = read(ADAPTER / (build + '-verdict.json'))
        same(proof.pop('flavor'), build, 'flavor')
        inputs = sources[build] = proof.pop('sources')
        same(len(inputs), 91, build, 'source file count')
        hashes(inputs)
        patch = patches[build + '.patch']
        same(proof['patch'], sha(patch), build, 'patch')
        module = patch.split(b'+++ b/src/probe.rt\n')[1].split(b'--- a/src/json.rt\n')[0]
        added = module.splitlines(keepends=True)[1:]
        require(all(line.startswith(b'+') for line in added), build, 'probe patch')
        module = b''.join(line[1:] for line in added)
        require(module.startswith((ADAPTER / 'probe.rt').read_bytes()), build, 'probe source')
        same(sha(module), inputs['src/probe.rt'], build, 'compiled probe')
        same(set(proof['steps']), {'bodies', 'theorem', 'verdict'}, build, 'steps')
        for step, result in proof['steps'].items():
            cmd = result.pop('command')
            require(result.pop('elapsed') > 0, build, step, 'non-positive duration')
            same(cmd[1:4], [step, '--crate-name', 'rjaq'], build, step)
            require(not set(cmd).intersection(['--trial', '--unproved', '--only', '--no-callees']),
                    build, 'unexpected scope', step)
            if step == 'verdict':
                require('-O3' in cmd and cmd.count('--bodies') == 8, build, step)
            if step == 'theorem':
                require(cmd.count('--antt') == 2 and cmd.count('--contracts') == 7, build, step)
            same(result['status'], 0, build, step)
            hashes({k: result[k] for k in ('sha256', 'log_sha256')})
        hashes({k: proof[k] for k in ('compiler', 'build', 'verdict')})
        same(proof['compiler'], calibration['compiler'], build, 'compiler')
        same(proof['verdict'], proof['steps']['verdict']['sha256'], build, 'verdict')
        same(proof['equal'], proof['build'] == proof['verdict'], build, 'build comparison')
        same(proof, ids['artifacts'][build], build)
    a, b = sources.values()
    same(set(a), set(b), 'source names')
    same({k for k in a if a[k] != b[k]}, {'src/json.rt', 'src/json/ranges.rt', 'src/probe.rt'},
         'instrumented files')
    same(calibration['counting'], ids['artifacts']['count']['build'], 'calibration binary')
    same(calibration['command'][1:4], ['build', '--unproved', '-O3'], 'calibration flags')
    hashes({'control': calibration['control']})
    require(calibration['control'] != calibration['counting'], 'control binary')
    same(calibration['patch'], ids['source_files']['all-control.patch'], 'calibration patch')
    changes = [s for s in patches['all-control.patch'].decode().splitlines()
               if s.startswith(('+', '-')) and not s.startswith(('+++', '---'))]
    same(changes, ['-        let result = r.next(false, Keep::Skip);',
                   '+        let result = r.next(false, Keep::All);'], 'positive control')
    return {k: ids['artifacts'][k]['verdict'] for k in BUILDS}


def visit(value, counts):
    """Independent traversal for the four unique-key, integer-only workloads."""
    counts['value_returns'] += 1
    if type(value) is dict:
        counts['objects'] += 1
        counts['quoted_keys'] += len(value)
        counts['key_bytes'] += sum(len(key.encode()) for key in value)
        for child in value.values():
            visit(child, counts)
    elif type(value) is list:
        counts['arrays'] += 1
        counts['array_pushes'] += len(value)
        for child in value:
            visit(child, counts)
    elif type(value) is str:
        counts['strings'] += 1
        counts['value_bytes'] += len(value.encode())
    else:
        counts[{bool: 'bools', int: 'ints', type(None): 'literal_nulls'}[type(value)]] += 1


def decode(name, raw):
    # All source bytes are ASCII, including escaped Unicode. Python indices
    # therefore match input byte offsets even for adjacent or multiline rows.
    data = raw.decode('ascii')
    strict = name in CASES
    decoder = json.JSONDecoder(object_pairs_hook=unique if strict else None)
    pos, rows, largest, limit = 0, 0, 0, WINDOW
    counts, trace, output = Counter(), bytearray(), bytearray()
    broken = False
    while pos < len(data):
        start = re.compile(r'[ \n\t\r]*').match(data, pos).end()
        if start == len(data):
            break
        try:
            row, end = decoder.raw_decode(data, start)
        except json.JSONDecodeError as exc:
            # CPython diagnoses the comma or the closing bracket, depending on the release.
            same((name, exc.lineno), ('tail-error', 2), 'invalid JSON')
            require(exc.colno in (17, 18), 'unexpected invalid column', exc.colno)
            same(exc.doc.splitlines()[1], '{"n":2,"tail":[1,]}', 'invalid row')
            broken = True
            break
        rows += 1
        trace.extend(f'{rows}\t{start}\t{end}\n'.encode())
        largest = max(largest, end - start)
        output.extend((json.dumps(row.get('n'), ensure_ascii=False, separators=(',', ':')) + '\n').encode())
        if strict:
            visit(row, counts)
            counts['rows'] += 1
            if type(row['n']) is str:
                counts['selected_texts'] += 1
                counts['selected_bytes'] += len(row['n'].encode())
            else:
                require(type(row['n']) is int, name, 'unexpected selected type')
            # A full Window compacts from the preceding committed end.
            # In these workloads only integer tokens contain decimal digits.
            if end > limit:
                prefix = re.search(r'[0-9]+\Z', data[start:limit])
                if prefix:
                    counts['slow'] += 1
                    counts['prefix'] += len(prefix.group())
                limit = pos + WINDOW
        pos = end
    same(broken, name == 'tail-error', name, 'malformed suffix')
    return rows, largest, bytes(output), bytes(trace), counts


def fixtures(folder, ids):
    subprocess.run([sys.executable, '-IBS', str(ADAPTER / 'generate.py'), str(folder)],
                   cwd=folder, stdout=subprocess.DEVNULL, check=True)
    same(sha((folder / 'files.json').read_bytes()), ids['fixture_metadata'], 'fixture manifest')
    manifest = read(folder / 'files.json')
    same(set(manifest), set(CASES) | {'spacing', 'escape', 'empty', 'tail-error', 'outlier'}, 'fixtures')
    specs, counts = {}, {}
    for name, meta in manifest.items():
        raw = (folder / (name + '.jsonl')).read_bytes()
        rows, largest, output, trace, c = decode(name, raw)
        same(meta, dict(rows=rows, bytes=len(raw), largest=largest, input=sha(raw), output=sha(output),
                        output_bytes=len(output), ranges=sha(trace)), name, 'manifest')
        for ext, expected in [('.out', output), ('.tsv', trace)]:
            require((folder / (name + ext)).read_bytes() == expected, name, ext)
        specs[name] = (raw, output, trace)
        counts[name] = c
        extra = {'key_bytes', 'value_bytes', 'array_pushes', 'slow', 'prefix'}
        meta['source_counts'] = {k: v for k, v in c.items() if k not in extra} if name in CASES else None
    # Read the four literal extension / error controls without importing check.py.
    tree = ast.parse((ADAPTER / 'check.py').read_bytes())
    literal, = [n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == 'tests' for t in n.targets)]
    controls = ast.literal_eval(literal)
    same(set(controls), {'composite', 'byte-wrapper', 'precedence', 'same-line-error'}, 'controls')
    for name, (raw, output, trace, _) in controls.items():
        specs[name] = (raw, output, trace or f'1\t0\t{len(raw)-1}\n'.encode())
    return specs, manifest, counts


def check_counts(c, *where):
    same(set(c), set(ZERO), *where, 'counters')
    require(all(type(v) is int and v >= 0 for v in c.values()), *where, 'invalid count')
    groups = {
        'containers': 'objects arrays maps',
        'inline_scalars': 'ints bools floats literal_nulls',
        'skip_inline_scalars': 'skip_ints skip_bools skip_floats skip_literal_nulls',
        'value_returns': 'null_returns ints bools floats containers text_values byte_values number_strings skip_byte_wrappers',
        'materialized_values': 'key_strings containers text_values byte_values number_strings',
        'materialized_bytes': 'key_bytes value_bytes',
    }
    for k, parts in groups.items():
        same(c[k], sum(c[p] for p in parts.split()), *where, k)
    for k in ('ints', 'bools', 'floats', 'literal_nulls', 'inline_scalars'):
        require(c['skip_' + k] <= c[k], *where, k)
    require(c['fast_ints'] <= c['ints'] and c['literal_nulls'] <= c['null_returns']
            and c['skip_returns'] <= c['value_returns'], *where, 'return counts')
    same(c['skip_string_bytes'], 0, *where, 'skipped text payload')


def control_scan(name, raw, width, window, evaluate):
    """Count completed tokens even on the invalid suffixes, independent of the TSV."""
    if name == 'precedence' and evaluate:
        raw = raw[:10]
    elif b',]' in raw:
        raw = raw[:raw.index(b',]')+1]
    if name == 'outlier' and window <= WINDOW:
        # Only one window fits beyond row one. The pending quoted payload
        # has no closing delimiter, so its parser never returns a value.
        raw = raw[:raw.index(b'"X')] if window else b''
    c = ZERO.copy()
    tokens = rb'b?"(?:[^"\\]|\\.)*"|true|false|null|-?\d+(?:\.\d+)?|[}\]]'
    for match in re.finditer(tokens, raw):
        token = match.group()
        if token.startswith(b'"'):
            c['skip_strings'] += 1
            if raw[match.end():match.end()+4].lstrip().startswith(b':'):
                c['quoted_keys'] += 1
                continue
        elif token.startswith(b'b"'):
            c['skip_byte_wrappers'] += 1
        elif token in (b'true', b'false'):
            c['bools'] += 1
        elif token == b'null':
            c['literal_nulls'] += 1
        elif token in (b'}', b']'):
            c['skip_objects' if token == b'}' else 'skip_arrays'] += 1
        elif (b'.' in token or abs(int(token)) >= 2**63
              or (width and match.start() // width != match.end() // width)):
            c['skip_numbers'] += 1
        else:
            c['ints'] += 1
        c['value_returns'] += 1
    c['skip_returns'] = c['value_returns']
    c['null_returns'] = c['value_returns'] - c['ints'] - c['bools'] - c['skip_byte_wrappers']
    c['fast_ints'] = c['ints']
    c['inline_scalars'] = c['ints'] + c['bools'] + c['literal_nulls']
    for key in ('inline_scalars', 'ints', 'bools', 'literal_nulls'):
        c['skip_' + key] = c[key]
    return c


def workload_counts(name, raw, c, meta, records, calibration, ids):
    n, s, k = c['rows'], c['selected_texts'], c['quoted_keys']
    total, i, b, z = c['value_returns'], c['ints'], c['bools'], c['literal_nulls']
    objects, arrays, strings = c['objects'], c['arrays'], c['strings']
    fast = i - c['slow']
    inline = i + b + z
    skip = dict(ZERO, value_returns=total, skip_returns=total, null_returns=total-fast-b,
                literal_nulls=z, ints=fast, fast_ints=fast, bools=b, skip_ints=fast,
                skip_bools=b, skip_literal_nulls=z, skip_numbers=c['slow'], quoted_keys=k,
                skip_strings=k+strings, skip_objects=objects, skip_arrays=arrays,
                inline_scalars=fast+b+z, skip_inline_scalars=fast+b+z)
    # In a complete slice each outer object retains one key and one .n value.
    evaluate = dict(ZERO, value_returns=total, skip_returns=total-2*n, null_returns=total-i-b-n-s,
                    literal_nulls=z, ints=i, fast_ints=i, bools=b, skip_ints=i-n+s, skip_bools=b,
                    skip_literal_nulls=z, text_values=s, objects=n, value_bytes=c['selected_bytes'],
                    quoted_keys=k, key_strings=n, key_bytes=n, skip_strings=k-2*n+strings-s,
                    skip_objects=objects-n, skip_arrays=arrays, field_inserts=n, inline_scalars=inline,
                    skip_inline_scalars=inline-n+s, materialized_values=2*n+s,
                    materialized_bytes=n+c['selected_bytes'], containers=n)
    expected = dict(value_returns=total, objects=objects, arrays=arrays, key_strings=k,
                    key_bytes=c['key_bytes'], ints=i, bools=b, literal_nulls=z, text_values=strings,
                    value_bytes=c['value_bytes'], array_pushes=c['array_pushes'], field_inserts=k,
                    containers=objects+arrays, materialized_values=objects+arrays+k+strings,
                    materialized_bytes=c['key_bytes']+c['value_bytes'], inline_scalars=inline)
    all_values = dict(ZERO, **expected, quoted_keys=k, fast_ints=fast, null_returns=z,
                      number_prefix_bytes=c['prefix'])
    check_counts(all_values, name, 'Keep::All')
    require(all_values['materialized_values'] > 0 and all_values['materialized_bytes'] > 0,
            name, 'control insensitive')
    pair = dict(input=meta['input'], offsets=meta['ranges'])
    same(calibration['cases'][name], dict(pair, skip=skip, all=all_values,
         expected={k: v for k, v in expected.items() if v}), name, 'calibration')
    same(ids['cases'][name], dict(pair, discovery=skip, evaluation=evaluate, positive_control=all_values),
         name, 'identities')
    same(records['discover']['discovery'], skip, name, 'Keep::Skip')
    same(records['evaluate']['evaluation'], evaluate, name, 'evaluation')
    # The serial buffer may split a token. A skipped integer in the slow path
    # returns a placeholder. A split unselected key may require decoding.
    serial = records['serial']['serial']
    # The native BufReader in these runs reads 8192 bytes at a time.
    extra = slow = selected_slow = prefixes = 0
    key = b'"x"' if name == 'small' else b'"tail"'
    for end in range(8192, len(raw), 8192):
        extra += any(raw.startswith(key, end-offset) for offset in range(1, len(key)))
        prefix = re.search(rb'[0-9]+\Z', raw[end-8:end])
        if prefix:
            length = len(prefix.group())
            if raw[end-length-4:end-length] == b'"n":':
                selected_slow += 1
                prefixes += length
            else:
                slow += 1
    same(serial, dict(evaluate, key_strings=n+extra, key_bytes=n+extra*(1 if name == 'small' else 4),
                      materialized_values=2*n+s+extra,
                      materialized_bytes=c['selected_bytes']+n+extra*(len(key)-2),
                      skip_numbers=slow, ints=i-slow, skip_ints=i-n+s-slow,
                      null_returns=evaluate['null_returns']+slow, inline_scalars=inline-slow,
                      skip_inline_scalars=inline-n+s-slow, fast_ints=i-slow-selected_slow,
                      number_prefix_bytes=prefixes), name, 'serial')
    print(f"{name:10}  {skip['materialized_values']:10d}  {skip['inline_scalars']:9d}"
          f"  {skip['skip_numbers']:7d}  {all_values['materialized_values']:10d}"
          f"  {all_values['materialized_bytes']:10d}  {evaluate['value_bytes']:10d}")


def diagnostic(name):
    base = dict(kind='diagnostic', file=name+'.jsonl', status=5)
    if name == 'precedence':
        return dict(base, category='evaluation', message='cannot index [] with "n"')
    if name in ('tail-error', 'same-line-error'):
        line, byte = (2, 17) if name == 'tail-error' else (1, 26)
        return dict(base, category='input', line=line, byte=byte, code='invalid_input',
                    message=f'input starting at line {line}: expected JSON value at byte {byte}')
    return ''


def span_stats(trace):
    spans = [tuple(map(int, line.split(b'\t'))) for line in trace.splitlines()]
    sizes = [end-start for _, start, end in spans]
    return dict(ready=len(spans), committed=len(spans), committed_end=spans[-1][2] if spans else 0,
                range_bytes=sum(sizes), largest=max(sizes, default=0))


def check_pair(timing, binaries):
    main = read(ROOT / 'checks-main.json')
    stable = read(ADAPTER / 'checks-verdict.json')
    for report, name in [(main, 'current'), (stable, 'stable')]:
        same(report.pop('reference'), timing['sha256'][name], name, 'CLI binary')
        same(report['binaries'], binaries, name, 'adapters')
        same(report['passed'], 162, name, 'total')
        same(len(report['tests']), 162, name, 'records')
        for test in report['tests']:
            if test['stderr']:
                d = json.loads(test['stderr'], object_pairs_hook=unique)
                d['file'] = Path(d['file']).name
                test['stderr'] = d
    same(stable, main, 'stable/current checks')
    return main


def check_tests(report, specs, manifest, counts, calibration, ids):
    same(report['fixtures'], manifest, 'fixtures')
    same(set(calibration['cases']), set(CASES), 'calibration cases')
    same(set(ids['cases']), set(CASES), 'identity cases')
    tests = {}
    for t in report['tests']:
        key = (t['name'], t['stats']['window'], t['stats']['width'], t['build'], t['mode'])
        require(key not in tests, 'repeated configuration', key)
        tests[key] = t
    configs = [(n, WINDOW, 0) for n in specs]
    configs += [(n, WINDOW, w) for n in ('spacing', 'escape', 'tail-error') for w in (1, 2, 3, 7)]
    configs += [('outlier', 0, 0), ('outlier', 2*WINDOW, 0)]
    stats = {}
    print('case        skip values     inline   slow #  all values   all bytes   .n payload')
    for name, window, width in configs:
        raw, output, trace = specs[name]
        error = diagnostic(name)
        stop = bool(error)
        if name == 'outlier' and window <= WINDOW:
            trace = trace.splitlines(keepends=True)[0] if window else b''
            stop = True
        spans = span_stats(trace)
        observed = {}
        for build, mode in itertools.product(BUILDS, MODES[2:]):
            key = (name, window, width, build, mode)
            test = tests.pop(key)
            record = test['stats']
            discover, serial = mode == 'discover', mode == 'serial'
            prior = mode == 'evaluate' and name == 'precedence'
            fields = span_stats(b'') if serial else spans.copy()
            if prior:
                fields.update(committed=1, committed_end=7)
            evaluated = fields['committed'] if mode == 'evaluate' else 0
            fallback = stop and not serial and not prior
            fields.update(mode=mode, window=window, width=width, input_bytes=len(raw), evaluated=evaluated,
                          serial_rows=0 if discover else output.count(b'\n')-evaluated, fallback=fallback)
            for phase in PHASES:
                if build == 'plain':
                    fields[phase] = None
                    continue
                c = fields[phase] = record[phase]
                check_counts(c, key, phase)
                if ((phase == 'discovery' and serial) or (phase == 'evaluation' and mode != 'evaluate')
                        or (phase == 'serial' and not (serial or (mode == 'evaluate' and fallback)))):
                    same(c, ZERO, key, phase, 'unused stage')
                if phase == 'discovery':
                    same(c['skip_returns'], c['value_returns'], key, 'skip mode')
                    same(c['skip_inline_scalars'], c['inline_scalars'], key, 'transient scalars')
                    for k in ('materialized_values', 'materialized_bytes', 'number_prefix_bytes',
                              'array_pushes', 'field_inserts'):
                        same(c[k], 0, key, k)
            if build == 'count':
                observed[mode] = record
            elif name in CASES:
                stats[name + '.' + mode] = record
            code = (42 if stop else 0) if discover else (5 if error else 0)
            same(test, dict(name=name, build=build, mode=mode, stats=fields, code=code,
                            stderr='' if discover else error, stdout_sha256=sha(b'' if discover else output),
                            offset_sha256=sha(b'' if serial else trace)), key)
        if name != 'precedence':
            same(observed['discover']['discovery'], observed['evaluate']['discovery'], name, width, 'scan')
        if name in CASES:
            workload_counts(name, raw, counts[name], manifest[name], observed, calibration, ids)
        else:
            for mode in ('discover', 'evaluate'):
                same(observed[mode]['discovery'], control_scan(name, raw, width, window, mode == 'evaluate'),
                     name, width, window, mode, 'tokens')
        if name == 'composite':
            ev = observed['evaluate']['evaluation']
            check = dict(materialized_bytes=43, materialized_values=9, number_strings=2, key_strings=3,
                         containers=3, array_pushes=6, field_inserts=3)
            same({k: ev[k] for k in check}, check, name)
        if name == 'byte-wrapper':
            same(observed['discover']['discovery']['skip_byte_wrappers'], 1, name)
    require(not tests, 'extra configurations', list(tests))
    return stats


def check_timing(timing, ids, binaries, stats, manifest):
    same(timing['seed'], 711, 'seed')
    same(timing['stats'], stats, 'timed adapter vs plain checks')
    same(timing['versions'], dict(stable='rjaq 0.19.0', current='rjaq 0.19.0'), 'versions')
    same(set(timing['sha256']), {'stable', 'current', 'timer', 'adapter', 'meter'}, 'tools')
    hashes(timing['sha256'])
    same(timing['sha256']['stable'], ids['release'], 'release')
    same(timing['sha256']['adapter'], binaries['plain'], 'timed adapter')
    same(len(timing['platform']['affinity']), 1, 'affinity')
    require(timing['sha256']['stable'] != timing['sha256']['current'], 'identical CLI digests')
    rng = random.Random(711)
    samples = timing['samples']
    same(len(samples), 120, 'samples')
    groups = {(n, m): [] for n, m in itertools.product(CASES, MODES)}
    for rep in range(6):
        order = list(groups)
        rng.shuffle(order)
        for index, (name, mode) in enumerate(order):
            sample = samples[rep*len(order)+index]
            metrics = {k: sample[k] for k in ('wall_ns', 'peak_kib', 'block_in', 'block_out')}
            require(all(type(v) is int and v >= 0 for v in metrics.values())
                    and metrics['wall_ns'] > 0 and metrics['peak_kib'] > 0, 'bad measurements', sample)
            stdout = sha(b'') if mode == 'discover' else manifest[name]['output']
            same(sample, dict(metrics, repetition=rep, warmup=rep == 0, case=name, mode=mode,
                              stdout=stdout, stderr=sha(b''), exit=0, timeout=False, memory_limit=False),
                 'sample', rep, name, mode)
            if rep:
                groups[name, mode].append(metrics)
    summary = {name: {} for name in CASES}
    for (name, mode), group in groups.items():
        same(len(group), 5, name, mode, 'measured samples')
        wall = [m['wall_ns'] for m in group]
        rss = [m['peak_kib'] for m in group]
        summary[name][mode] = dict(wall_ns=statistics.median(wall), peak_kib=statistics.median(rss),
                                   max_peak_kib=max(rss), min_ns=min(wall), max_ns=max(wall))
    same(timing['summary'], summary, 'timing summary')
    print('Median wall ns / peak KiB (one warmup excluded per cell)')
    print('case      ', *(f'{mode:>16}' for mode in MODES))
    for name, modes in summary.items():
        cells = [f"{s['wall_ns']}/{s['peak_kib']}" for s in modes.values()]
        print(f'{name:10}', *(f'{cell:>16}' for cell in cells))


def main():
    ids = read(ADAPTER / 'identities.json')
    calibration = read(ADAPTER / 'calibration.json')
    timing = read(ROOT / 'timing.json')
    binaries = check_builds(ids, calibration)
    report = check_pair(timing, binaries)
    with tempfile.TemporaryDirectory(prefix='evidence-711-') as tmp:
        specs, manifest, counts = fixtures(Path(tmp), ids)
    stats = check_tests(report, specs, manifest, counts, calibration, ids)
    check_timing(timing, ids, binaries, stats, manifest)
    for suffix in ('b', 'c'):
        other = read(ROOT / ('timing-' + suffix + '.json'))
        same(other['sha256'], timing['sha256'], 'repeat tools')
        check_timing(other, ids, binaries, stats, manifest)
    print('PASS  15 adapter files, 2 verdict records, 9 generated fixtures, 4 control inputs,')
    print('      162 matching checks per CLI, 4 Keep::All calibrations, 360 timing samples, 60 medians')


if __name__ == '__main__':
    main()
