"""Run one Linux paired block. Both verdicts are required. Timing has no CI role."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import resource
import runpy
import subprocess as sp
import tempfile
import time

SEEDS = {"aa1": 871101, "aa2": 871202, "ab1": 871303, "ab2": 871404}
CASES = ("wide", "events", "whole", "short", "skew", "oversize")
THREADS = (0, 1, 2, 4, 8)
TIMER = "8f691f006f1e922e59889531a641409df3652f95095bf492191dfac1c61c57ab"
HERE = Path(__file__).resolve().parent


def require(ok, context):
    if not ok:
        raise ValueError(context)


def dump(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def info(p):
    return dict(bytes=p.stat().st_size, sha256=sha(p))


def command(case, threads):
    whole = case in ("whole", "short")
    file = "events" if case == "whole" else case
    return ["-c", *(["--threads", str(threads)] if threads else []),
            "." if whole else ".usage.total_tokens", file + ".jsonl"]


def fixtures(folder):
    files = runpy.run_path(str(HERE / "fixtures.py"))["generate"](folder)
    short = b"".join(b'{"n":%d}\n' % i for i in range(16384))
    dest = folder / "short.jsonl"
    dest.write_bytes(short)
    files[dest.name] = dict(info(dest), rows=16384, max_line=max(map(len, short.splitlines(True))))
    for item in files.values():
        item.pop("max_line")
    return files


def expected(case, files):
    name = command(case, 0)[-1] if case in ("whole", "short") else case + ".out"
    return {k: files[name][k] for k in ("bytes", "sha256")}


def identity(repo, revision, location):
    def git(*args):
        return sp.check_output(["git", "-C", repo, *args], text=True).strip()
    require(git("rev-parse", revision + "^{commit}") == revision, revision)
    record = dict(commit=revision, tree=git("rev-parse", revision + "^{tree}"))
    for name in ("rjaq", "rjaq_test_harness"):
        artifact = location / name
        digest = sha(artifact)
        verdict = sha(location / (name + ".verdict"))
        require(digest == verdict and os.access(artifact, os.X_OK), name)
        record[name] = dict(sha256=digest, verdict=verdict)
    return record


def schedule(block):
    rng = random.Random(SEEDS[block])
    keys = [(c, n) for c in CASES for n in THREADS]
    for kind, trials in (("time", 100), ("rss", 15)):
        for trial in range(trials + 1):
            rng.shuffle(keys)
            for case, requested in keys:
                sides = ["a", "b"]
                rng.shuffle(sides)
                for place, side in enumerate(sides):
                    yield kind, trial, case, requested, place, side


def configuration(cpus, observer):
    cores = []
    for c in [*cpus, observer]:
        root = Path(f"/sys/devices/system/cpu/cpu{c}/topology")
        cores.append([int((root / f).read_text()) for f in ("physical_package_id", "core_id")])
    require(len(cpus) == 8 and len(set(map(tuple, cores))) == 9, cores)
    for limit in (resource.RLIMIT_AS, resource.RLIMIT_DATA):
        require(resource.getrlimit(limit)[0] == resource.RLIM_INFINITY, limit)
    cpu = next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
               if s.startswith("model name"))
    return dict(cpu=cpu, topology=cores, cpus=cpus, observer=observer, arch=platform.machine(),
                kernel=platform.release(), python=platform.python_version(),
                clock=time.get_clock_info("monotonic").implementation,
                page_size=os.sysconf("SC_PAGESIZE"))


def trial(binary, cmd, kind, timer, meter, folder, cpus, observer):
    cost = folder / "cost"
    argv = [str(binary), *cmd]
    if kind == "rss":
        argv = [str(timer), "-q", "-f", "%M %I %O", "-o", cost.name, "--", *argv]
    env = dict(PATH="/usr/bin:/bin", TZ="UTC", LC_ALL="C.UTF-8", NO_COLOR="1", HOME=str(folder),
               TMPDIR=str(folder))
    os.sched_setaffinity(0, cpus)
    require(set(os.sched_getaffinity(0)) == set(cpus), cpus)
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic_ns()
    with sp.Popen(argv, cwd=folder, env=env, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE,
                  start_new_session=True) as child:
        try:
            os.sched_setaffinity(0, [observer])
            event = meter["collect"](meter["observe"](child, start, 30))
            status = child.wait()
            elapsed = time.monotonic_ns() - start
        except BaseException:
            meter["stop"](child)
            raise
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    event.update(status=status, wall_ns=elapsed, user_us=round(1e6 * (after.ru_utime - before.ru_utime)),
                 system_us=round(1e6 * (after.ru_stime - before.ru_stime)),
                 blocks_in=after.ru_inblock - before.ru_inblock, blocks_out=after.ru_oublock - before.ru_oublock,
                 swaps=after.ru_nswap - before.ru_nswap, voluntary=after.ru_nvcsw - before.ru_nvcsw,
                 preemptions=after.ru_nivcsw - before.ru_nivcsw)
    if kind == "rss":
        event["peak_kib"], event["fs_in"], event["fs_out"] = map(int, cost.read_text().split())
        cost.unlink()
    return event


def validate(event, kind, expected):
    require(event["status"] == 0 and not event["timed_out"] and event["output"] == "complete", event)
    require(event["stdout"] == expected and event["stderr"] == dict(bytes=0, sha256=hashlib.sha256().hexdigest()),
            event)
    require(0 < event["first_byte_ns"] <= event["first_record_ns"] <= event["wall_ns"]
            and 0 < event["exit_ns"] <= event["wall_ns"], event)
    require((kind == "rss") == ("peak_kib" in event) and event.get("peak_kib", 1) > 0, event)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", choices=SEEDS)
    parser.add_argument("out", type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--tip", required=True)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--time", required=True, type=Path)
    parser.add_argument("--cpus", default="26,28,30,32,34,36,38,40")
    parser.add_argument("--observer", type=int, default=44)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    cpus = list(map(int, args.cpus.split(",")))
    host = configuration(cpus, args.observer)
    timer = args.time.resolve(strict=True)
    require(sha(timer) == TIMER, "GNU time")
    block = args.block
    aa = block.startswith("aa")
    repos = dict(before=identity(args.repo, args.base, args.before), after=identity(args.repo, args.tip, args.after))
    paths = {"a": args.before.resolve(), "b": (args.before if aa else args.after).resolve()}
    script = args.repo / "scripts/jsonl_first_result.py"
    meter = runpy.run_path(str(script))
    scripts = {s.name: sha(s) for s in [script, HERE / "paired.py", HERE / "fixtures.py"]}
    noise = None if aa else sha(args.out / "noise.json")
    if not aa:
        plan = json.loads((args.out / "noise.json").read_bytes())
        require(plan["programs"] == repos and plan["host"] == host and plan["scripts"] == scripts,
                "A/A measurements must precede comparison on the same builds and host")
        require(set(plan["raw"]) == {"aa1", "aa2"}, "two independent calibration blocks")
        for label, digest in plan["raw"].items():
            calibration = args.out / (label + ".jsonl")
            require(sha(calibration) == digest, label)
            with calibration.open("rb") as measured:
                require(sum(1 for _ in measured) == 7021, label)
    with tempfile.TemporaryDirectory() as tmp, (args.out / (block + ".jsonl")).open("x") as out:
        folder = Path(tmp)
        files = fixtures(folder)
        def write(row):
            print(dump(row), file=out, flush=True)
        write(dict(block=block, date=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   programs=repos, host=host, scripts=scripts, seed=SEEDS[block], files=files, timer=TIMER,
                   noise=noise, policy="a=before, b=before on A/A or after on A/B",
                   commands={f"{c}.{n}": command(c, n) for c in CASES for n in THREADS}))
        last = None
        for key in schedule(block):
            kind, trial_no, case, request, position, side = key
            if last != (kind, trial_no):
                if trial_no % 10 == 0 or trial_no == 15:
                    print(block, kind, trial_no, datetime.datetime.now(datetime.timezone.utc).isoformat(), flush=True)
                last = kind, trial_no
            event = trial(paths[side] / "rjaq", command(case, request), kind, timer, meter,
                          folder, cpus, args.observer)
            write([*key, event])
            validate(event, kind, expected(case, files))
        for name, item in files.items():
            require(sha(folder / name) == item["sha256"], name)
        require(set(p.name for p in folder.iterdir()) == set(files), "unexpected files")
        require(identity(args.repo, args.base, args.before) == repos["before"]
                and identity(args.repo, args.tip, args.after) == repos["after"], "build changed")
        require(sha(timer) == TIMER, "timer changed")
        for source in [script, HERE / "paired.py", HERE / "fixtures.py"]:
            require(sha(source) == scripts[source.name], "measurement tool changed")
    with (args.out / (block + ".jsonl")).open("rb") as measured:
        require(sum(1 for _ in measured) == 7021, block)


if __name__ == "__main__":
    main()
