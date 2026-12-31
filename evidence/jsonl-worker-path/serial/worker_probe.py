"""Untimed Linux checks. Compare two CLIs and two instrumented test adapters on identical input."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import tempfile


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def record(**fields):
    print(json.dumps(fields, sort_keys=True, separators=(",", ":")), flush=True)


def cases(data):
    for name in ("events", "wide", "skew", "oversize"):
        src = (data / (name + ".jsonl")).read_bytes()
        want = (data / (name + ".out")).read_bytes()
        handoff = ("window", 4096) if name == "oversize" else None
        yield name, ".usage.total_tokens", src, want, handoff
        if name == "events":
            yield "whole", ".", src, src, None
    short = b"".join(b'{"n":%d}\n' % i for i in range(16384))
    yield "short", ".", short, short, None
    first = b'{"pad":"' + b'x' * 65536 + b'","a":{"n":3}}\n'
    prefix = first + b'{"a":{"n":3}}\n' * 255
    suffix = b'{"a":{"n":17}}\n'
    ok = b"3\n" * 256
    yield "stale", ".a.n", prefix + b'{"a":{"n":1},"\\u0061":{"k":2}}\n' + suffix, ok + b"null\n17\n", None
    yield "bad", ".a.n", prefix + b'{"a":{"n":1},"x":[1,]}\n' + suffix, ok, ("window", 256)
    yield "wrong", ".a.n", prefix + b'{"a":{"n":1},"\\u0061":[1,2]}\n' + suffix, ok, ("evaluation", 256)
    wide = b'"' + b'y' * 98304 + b'"'
    row = b'{"a":{"n":' + wide + b'}}\n'
    yield "budget", ".a.n", prefix + row + suffix, ok + wide + b"\n17\n", ("budget", 256)


def traced(root, cmd, workers, keep, tag):
    trace = root / "threads.trace" if keep is None else keep / (tag + ".trace")
    args = ["strace", "--seccomp-bpf", "-f", "-q", "-o", trace, "-e", "trace=clone,clone3"]
    p = subprocess.run([*args, *cmd], capture_output=True, cwd=root, timeout=30)
    lines = trace.read_text().splitlines()
    starts = sum("CLONE_THREAD" in line and bool(re.search(r" = [1-9]\d*$", line)) for line in lines)
    exits = sum("+++ exited with " in line for line in lines)
    check((starts, exits) == (workers, workers + 1), (tag, lines))
    return (p.returncode, p.stdout, p.stderr), dict(starts=starts, exits=exits)


def blocked(root, cmd, workers, want):
    # Hold stdout at one page, then drain it. The first record must have been flushed
    # while all request workers are still alive. The other case closes before writing.
    with subprocess.Popen(cmd, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, pipesize=4096) as p:
        try:
            check(select.select([p.stdout], [], [], 15)[0], cmd)
            tasks = len(os.listdir(f"/proc/{p.pid}/task"))
            first = os.read(p.stdout.fileno(), 2)
            check(tasks == workers + 1 and first == b"0\n", (cmd, tasks, first))
            out, err = p.communicate(timeout=30)
            check((p.returncode, first + out, err) == (0, want, b""), cmd)
        finally:
            if p.poll() is None:
                p.kill()
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as sink:
        p = subprocess.run(cmd, cwd=root, stdin=subprocess.DEVNULL, stdout=sink,
                           stderr=subprocess.PIPE, timeout=15)
    check((p.returncode, p.stderr) == (141, b""), cmd)
    return dict(tasks=tasks, first=first.decode(), closed=p.returncode)


def adapter(root, cmd, n, rows, expected, handoff, case, mode):
    p = subprocess.run(cmd, cwd=root, capture_output=True, timeout=30)
    counters, stats, err = p.stderr.split(b"\n", 2)
    check((p.returncode, p.stdout, err) == expected, cmd)
    reason, late, copied, large, members = counters.decode().split()
    raw = stats.decode().split()
    names = "started joined active scheduled evaluated committed offset peak_slots peak_reply full".split()
    check(len(raw) == len(names) + 1, stats)
    s = dict(zip(names, map(int, raw[:-1]), strict=True))
    # Before the first commit the coordinator attempts 64 rows per slot.
    # Eight slots can fill a 512 KiB window on wide rows or the wide first row.
    if case in ("wide", "skew") and mode == "probe":
        room = 524288
        for i, row in enumerate(rows[:64 * n]):
            room -= len(row)
            if room < -1:
                handoff = ("window", i)
                break
    if case == "whole":
        # Each record reserves input_bytes * 32 + 16, before printing.
        room = 524288 // n
        for i, row in enumerate(rows[:64]):
            room -= (len(row) - 1) * 32 + 16
            if room < 0:
                handoff = ("budget", i)
                break
    why, committed = handoff or ("none", len(rows))
    offset = sum(map(len, rows[:committed])) - 1
    check((s["started"], s["joined"]) == (n, n), stats)
    check(0 < s["active"] <= n and s["peak_slots"] <= n and s["peak_reply"] * n <= 524288, stats)
    check((reason, s["committed"], s["offset"]) == (why, committed, offset), (cmd, stats, reason))
    check((raw[-1] == "true") == bool(handoff) and (late == "true") == (mode == "late"), stats)
    if not handoff:
        check(s["scheduled"] == s["evaluated"] == len(rows), stats)
    s.update(reason=reason, delayed=late == "true", span_bytes=int(copied), large_bytes=int(large),
             member_writes=int(members))
    return s


def exercise(root, args, builds):
    for name, query, src, want, handoff in cases(args.data):
        rows = src.splitlines(keepends=True)
        path = root / "events.jsonl"
        path.write_bytes(src)
        flags = ["--json-errors"] if name in ("bad", "wrong") else []
        tail = ["-c", query, path.name]
        expected = None
        record(case=name, input_bytes=len(src), input_sha256=digest(src), rows=len(rows),
               stdout_bytes=len(want), stdout_sha256=digest(want), args=flags + tail)
        for build, (cli, probe) in builds.items():
            for n in (0, 1, 2, 4, 8):
                threads = ["--threads", str(n)] if n else []
                cmd = [cli, *flags, "-c", *threads, query, path.name]
                workers = n if n > 1 else 0
                got, starts = traced(root, cmd, workers, args.traces, f"{build}-{name}-{n}")
                if expected is None:
                    expected = got
                    check(got[1] == want, (name, digest(got[1]), digest(want)))
                    if name == "bad":
                        error = json.loads(got[2])
                        check((got[0], error["line"], error["byte"]) == (5, 257, 20), got[2])
                    elif name == "wrong":
                        check(got[0] == 5 and b"cannot index [1,2]" in got[2], got[2])
                    else:
                        check((got[0], got[2]) == (0, b""), name)
                check(got == expected, cmd)
                info = dict(case=name, build=build, request=n or "default", public=starts,
                            status=got[0], stdout_sha256=digest(got[1]), stderr=got[2].decode())
                if name == "events":
                    info["pipe"] = blocked(root, cmd, workers, want)
                for mode in (["probe", "late"] if name == "skew" and n == 4 else ["probe"]):
                    if n == 0:
                        continue
                    call = [probe, mode, str(n), *flags, *tail]
                    stats = adapter(root, call, n, rows, expected, handoff, name, mode)
                    if name in ("wide", "events", "skew", "oversize"):
                        if build == "after":
                            check(stats["span_bytes"] == 0 and stats["member_writes"] == 2 * stats["evaluated"], stats)
                        else:
                            check(stats["span_bytes"] > 0 and stats["member_writes"] > 2 * stats["evaluated"], stats)
                    if name == "short":
                        check((stats["member_writes"], stats["span_bytes"]) == (16384, 16384), stats)
                    info[mode] = stats
                record(**info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "before", "after", "before_counter", "after_counter"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--traces", type=Path)
    args = parser.parse_args()
    if args.traces:
        args.traces = args.traces.resolve()
        args.traces.mkdir(parents=True, exist_ok=True)
    builds = {key: (getattr(args, key).resolve(), getattr(args, key + "_counter").resolve())
              for key in ("before", "after")}
    hashes = {p: digest(p.read_bytes()) for pair in builds.values() for p in pair}
    cpus = sorted(os.sched_getaffinity(0))
    check(len(cpus) >= 8, cpus)
    record(cpus=cpus, executables={key: dict(cli=hashes[cli], counter=hashes[probe])
                                   for key, (cli, probe) in builds.items()})
    with tempfile.TemporaryDirectory() as d:
        exercise(Path(d), args, builds)
    check(all(digest(p.read_bytes()) == sha for p, sha in hashes.items()), "executable changed")


if __name__ == "__main__":
    main()
