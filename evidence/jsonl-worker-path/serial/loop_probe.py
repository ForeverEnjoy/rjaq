"""Record actual serial-loop use in isolated, untimed copies of both CLI arms."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
REQUESTS = (0, 1, 2, 4, 8)
ARMS = ("before", "after")
MAIN = ("wide", "events", "whole", "short", "skew", "oversize")
EXTRA = ("stale", "bad", "wrong", "budget", "tiny", "stdin", "direct", "closed", "closed_tail")
COLUMNS = runpy.run_path(str(ROOT / "observe_source.py"))["KEYS"]
TOOL_LABELS = ("rattle", "core.rti", "std.rti", "core.rtc", "std.rtc", "core.rtb", "os.rtb",
               "access.rtb", "global.rtb", "alloc.rtb", "heap.rtb", "std.rtb",
               "observe_source.py", "build_observer.sh")
POOL = ("workers", "started", "joined", "active", "scheduled", "evaluated", "committed", "offset")
RESUME = ("committed", "offset", "line", "pending")


def check(test, detail):
    if not test:
        raise ValueError(detail)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    return sha(path.read_bytes())


def emit(data):
    print(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")), flush=True)


def matrix(probes, folder):
    worker = runpy.run_path(str(probes / "worker_probe.py"))
    runpy.run_path(str(probes / "fixtures.py"))["generate"](folder)
    for case, query, data, want, _ in worker["cases"](folder):
        yield case, query, data, want
    small = b'{"usage":{"total_tokens":3}}\n' * 3
    for name in ("tiny", "stdin"):
        yield name, ".usage.total_tokens", small, b"3\n" * 3
    large = b'"' + b"x" * 98304 + b'"'
    direct = (b'{"ok":true,"n":3}\n' * 256 + b'{"ok":true,"n":' + large +
              b'}\n{"ok":true,"n":17}\n')
    yield "direct", "select(.ok) | .n", direct, b"3\n" * 256 + large + b"\n17\n"
    yield "closed", ".usage.total_tokens", (folder / "events.jsonl").read_bytes(), b""
    yield "closed_tail", ".usage.total_tokens", b'{"usage":{"total_tokens":' + large + b'}}\n' + small, b""


def command(case, query, n):
    filename = case if case in MAIN and case != "whole" else "events"
    args = ["-c", *(["--threads", str(n)] if n else [])]
    if case in ("bad", "wrong"):
        args.append("--json-errors")
    return [*args, query, *([] if case == "stdin" else [filename + ".jsonl"])]


def stats(err):
    result, events = {}, []
    while err.startswith(b"@loop "):
        line, err = err.split(b"\n", 1)
        _, tag, *values = line.decode().split()
        check(tag not in result, line)
        events.append(tag)
        if tag == "execute":
            check(len(values) == 1, line)
            result[tag] = values[0]
        elif tag == "pool":
            numbers = dict(zip(POOL, map(int, values[:-2]), strict=True))
            check(values[-1] in ("true", "false"), line)
            result[tag] = dict(**numbers, reason=values[-2], failed=values[-1] == "true")
        else:
            check(tag in ("resume", "counts"), line)
            keys = RESUME if tag == "resume" else COLUMNS
            result[tag] = dict(zip(keys, map(int, values), strict=True))
    result["events"] = events
    return result, err


def launch(folder, path, argv, stdin, closed, public):
    trace = folder / "public.trace"
    cmd = [path, *argv]
    if public:
        cmd = ["strace", "--seccomp-bpf", "-f", "-q", "-o", trace, "-e", "trace=clone,clone3", *cmd]
    sink = subprocess.PIPE
    if closed:
        reader, sink = os.pipe()
        os.close(reader)
    try:
        p = subprocess.run(cmd, cwd=folder, input=stdin, stdin=subprocess.DEVNULL if stdin is None else None,
                           stdout=sink, stderr=subprocess.PIPE, timeout=30)
    finally:
        if closed:
            os.close(sink)
    if public:
        lines = trace.read_text().splitlines()
        starts = sum("CLONE_THREAD" in line and bool(re.search(r" = [1-9]\d*$", line)) for line in lines)
        exits = sum("+++ exited with " in line for line in lines)
        observed, err = dict(starts=starts, exits=exits), p.stderr
    else:
        observed, err = stats(p.stderr)
    return observed, (p.returncode, p.stdout or b"", err)


def expected_handoff(case, workers, lines):
    if case in ("bad", "wrong", "budget", "direct", "closed_tail"):
        reason = {"bad": "window", "wrong": "evaluation"}.get(case, "budget")
        return reason, 0 if case == "closed_tail" else 256
    if case == "oversize":
        return "window", 4096
    if case == "whole":
        remaining = 524288 // workers
        for i, line in enumerate(lines[:64]):
            remaining -= (len(line) - 1) * 32 + 16
            if remaining < 0:
                return "budget", i
    if case in ("wide", "skew"):
        remaining = 524288
        for i, line in enumerate(lines[:workers * 64]):
            remaining -= len(line)
            if remaining < -1:
                return "window", i
    return "none", 0 if case == "closed" else len(lines)


def validate(observation, lines, case, n):
    loop = observation["loop"]
    workers = n if n > 1 and case not in ("stdin", "tiny") else 0
    check(set(loop) == set(loop["events"]) | {"events"}, observation)
    if observation.get("public") is not None:
        check(observation["public"] == {"starts": workers, "exits": workers + 1}, observation)
    events = []
    committed = 0
    serial = workers == 0
    if workers:
        events.append("pool")
        pool = loop["pool"]
        reason, committed = expected_handoff(case, workers, lines)
        offset = sum(map(len, lines[:committed])) - 1 if committed else 0
        check(pool["workers"] == pool["started"] == pool["joined"] == workers, observation)
        check(0 < pool["active"] <= workers, observation)
        check(committed <= pool["evaluated"] <= pool["scheduled"] <= len(lines), observation)
        check((pool["reason"], pool["committed"], pool["offset"]) == (reason, committed, offset), observation)
        check(pool["failed"] == (case == "closed"), observation)
        serial = reason != "none"
        if serial:
            events.append("resume")
            check(loop["resume"] == dict(committed=committed, offset=offset, line=max(committed, 1),
                                          pending=pool["scheduled"] - committed), observation)
        elif case != "closed":
            check(committed == pool["evaluated"] == pool["scheduled"] == len(lines), observation)
    values = dict.fromkeys(COLUMNS, 0)
    values["stops"] = workers
    if serial:
        events.append("execute")
        plan = "direct" if case == "direct" else "records" if case in ("whole", "short") else "path"
        check(loop["execute"] == plan, observation)
        if plan == "direct":
            values["direct_rows"] = len(lines) - committed
        else:
            read_error = int(case == "bad")
            visit_error = int(case in ("wrong", "closed", "closed_tail"))
            eof = 1 - read_error - visit_error
            if case in ("bad", "wrong"):
                completed = 256 - committed
            elif case in ("closed", "closed_tail"):
                completed = 0
            else:
                completed = len(lines) - committed
            visits = completed + visit_error
            values.update(calls=1, reads=visits + read_error + eof, visits=visits, completed=completed,
                          eof=eof, read_error=read_error, visit_error=visit_error)
    check(loop["counts"] == values and loop["events"] == events + ["counts"], observation)
    return {k: v for k, v in loop.items() if k != "pool"} | {
        "pool": {k: v for k, v in loop.get("pool", {}).items() if k not in ("evaluated", "active")}}

def hashes(probes):
    sources = (ROOT / "build_observer.sh", ROOT / "observe_source.py", ROOT / "loop_probe.py",
               probes / "worker_probe.py", probes / "fixtures.py")
    return {p.name: identity(p) for p in sources}


def record(observer, cli):
    meta = {}
    for build, directory, exe in zip(ARMS, observer, cli, strict=True):
        for line in (directory / "observer.sha256").read_text().splitlines():
            digest, name = line.split()
            check(identity(directory / name) == digest, name)
        commit, tree = (directory / "observer-build").read_text().splitlines()
        item = dict(commit=commit, tree=tree, observer=identity(directory / "observe"),
                    source=identity(directory / "original.sha256"), instrumented=identity(directory / "observed.sha256"),
                    tools=dict(zip(TOOL_LABELS, (directory / "toolchain").read_text().splitlines(), strict=True)))
        if exe is not None:
            check(exe.read_bytes() == Path(str(exe) + ".verdict").read_bytes(), build)
            item.update(cli=identity(exe), verdict=identity(Path(str(exe) + ".verdict")))
        meta[build] = item
    check(meta["before"]["tools"] == meta["after"]["tools"], "Toolchain mismatch")
    check(meta["before"]["observer"] != meta["after"]["observer"], "Identical observer")
    if cli[0] is not None:
        check(meta["before"]["cli"] != meta["after"]["cli"], "Identical public build")
    return meta


def header_check(header, probes):
    check(header["sources"] == hashes(probes) and len(set(header["cpus"])) >= 8, header)
    info = header["executables"]
    for key in ARMS:
        arm = info[key]
        check(arm["cli"] == arm["verdict"] and arm["observer"] != arm["cli"], key)
        check(set(arm["tools"]) == set(TOOL_LABELS), key)
        for script in ("observe_source.py", "build_observer.sh"):
            check(arm["tools"][script] == header["sources"][script], script)
    for key in ("commit", "tree", "source", "instrumented", "observer", "cli"):
        check(info["before"][key] != info["after"][key], key)
    check(info["before"]["tools"] == info["after"]["tools"], "Different toolchains")


def outcome(case, got, want):
    status, out, err = got
    expected = 141 if case.startswith("closed") else 5 if case in ("bad", "wrong") else 0
    check((status, out) == (expected, want), (case, status, out[:24], err[:200]))
    if case == "bad":
        problem = json.loads(err)
        check(problem == dict(kind="diagnostic", line=257, byte=20, file="events.jsonl", category="input",
                              message="input starting at line 257: expected JSON value at byte 20",
                              status=5, code="invalid_input"), err)
    elif case == "wrong":
        problem = json.loads(err)
        check(problem == dict(kind="diagnostic", file="events.jsonl", category="evaluation",
                              message='cannot index [1,2] with "n"', status=5), err)
    else:
        check(not err, err)
    return dict(status=status, stdout_bytes=len(out), stdout_sha256=sha(out), stderr=err.decode())


def replay(probes, tmp, observer=None, cli=None, records=None):
    running = records is None
    seen = {}
    for case, query, data, want in matrix(probes, tmp / "inputs"):
        lines = data.splitlines(keepends=True)
        header = dict(case=case, rows=len(lines), input_bytes=len(data), input_sha256=sha(data),
                      expected_bytes=len(want), expected_sha256=sha(want))
        if running:
            emit(header)
        else:
            check(next(records) == header, case)
        stdin = data if case == "stdin" else None
        if running and stdin is None:
            (tmp / command(case, query, 0)[-1]).write_bytes(data)
        reference = None
        for n in REQUESTS:
            argv = command(case, query, n)
            previous = None
            for index, build in enumerate(ARMS):
                context = dict(case=case, request=n or "default", args=argv, build=build)
                key = (case, n, build)
                check(key not in seen, key)
                if running:
                    public = None
                    if cli[index] is not None:
                        public, got = launch(tmp, cli[index], argv, stdin, case.startswith("closed"), True)
                    observed, measured = launch(tmp, observer[index] / "observe", argv, stdin,
                                                case.startswith("closed"), False)
                    if public is not None:
                        check(measured == got, (context, "public differential", measured[0], measured[2][:240]))
                    check(reference is None or reference == measured, (context, "baseline output"))
                    reference = measured
                    row = dict(**context, public=public, loop=observed, **outcome(case, measured, want))
                    emit(row)
                else:
                    row = next(records)
                    check(all(row[k] == v for k, v in context.items()) and row["public"] is not None, context)
                    info = outcome(case, (row["status"], want, row["stderr"].encode()), want)
                    check(all(row[k] == v for k, v in info.items()), context)
                    check(reference is None or reference == info, (context, "baseline output"))
                    reference = info
                seen[key] = row
                route = validate(row, lines, case, n)
                check(previous is None or previous == route, (context, "route changed", route, previous))
                previous = route
    check(set(seen) == {(case, n, b) for case in MAIN + EXTRA for n in REQUESTS for b in ARMS}, "Incomplete matrix")
    if records is not None:
        check(next(records, None) is None, "Extra sample")
        table(seen)


def table(rows):
    display = ("case", "request", "starts", "status", "plan", "reason", "committed", "offset",
               "scheduled", "before_evaluated", "after_evaluated", "uncommitted", "resume_pending",
               *COLUMNS)
    print("\t".join(display))
    for case in MAIN + EXTRA:
        for n in REQUESTS:
            a, b = [rows[case, n, arm] for arm in ARMS]
            summary = a["loop"]
            pool = summary.get("pool", {})
            committed, assigned = pool.get("committed", 0), pool.get("scheduled", 0)
            evaluated = [row["loop"].get("pool", {}).get("evaluated", 0) for row in (a, b)]
            values = [case, a["request"], a["public"]["starts"], a["status"], summary.get("execute", "-"),
                      pool.get("reason", "-"), committed, pool.get("offset", 0), assigned, *evaluated,
                      assigned - committed, summary.get("resume", {}).get("pending", "-"),
                      *(summary["counts"][k] for k in COLUMNS)]
            print("\t".join(map(str, values)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("probes", type=Path, help="Directory containing the frozen fixture and worker probe scripts")
    p.add_argument("--observer", nargs=2, type=Path, help="Two build_observer.sh output directories")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--cli", nargs=2, type=Path, help="Two verdict-matched CLIs")
    group.add_argument("--rehearse", action="store_true", help="Observer-only preflight without public claims")
    group.add_argument("--verify", type=Path, help="Offline check of the archived observations")
    opt = p.parse_args()
    probes = opt.probes.resolve()
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as work:
        tmp = Path(work)
        if opt.verify:
            with opt.verify.open() as f:
                records = map(json.loads, f)
                header = next(records)
                header_check(header, probes)
                replay(probes, tmp, records=records)
            return
        check(opt.observer, "--observer required")
        obs = [directory.resolve() for directory in opt.observer]
        cli = [exe.resolve() for exe in opt.cli] if opt.cli else [None, None]
        cpus = sorted(os.sched_getaffinity(0))
        check(len(cpus) >= 8, cpus)
        for key in (resource.RLIMIT_AS, resource.RLIMIT_DATA):
            check(resource.getrlimit(key)[0] == resource.RLIM_INFINITY, key)
        inputs = dict(cpus=cpus, sources=hashes(probes), executables=record(obs, cli))
        if opt.cli:
            header_check(inputs, probes)
        emit(inputs)
        replay(probes, tmp, observer=obs, cli=cli)
        check(inputs == dict(cpus=sorted(os.sched_getaffinity(0)), sources=hashes(probes),
                             executables=record(obs, cli)), "Input changed")


if __name__ == "__main__":
    main()
