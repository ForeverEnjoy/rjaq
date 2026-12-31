"""Independent high-count repeat of paired.py on a quiet local build host."""
import argparse
import datetime
import json
import os
from pathlib import Path
import random
import runpy
import tempfile

from paired import (CASES, THREADS, TIMER, HERE, command, configuration, dump, expected, fixtures,
                    identity, require, sha, trial, validate)

SEEDS = dict(aa1=871511, aa2=871622, ab1=871733, ab2=871844)
COUNTS = {"time": 1000, "rss": 30}
N = sum((count + 1) * 2 * len(CASES) * len(THREADS) for count in COUNTS.values())


def schedule(block):
    rng = random.Random(SEEDS[block])
    cells = [(case, n) for case in CASES for n in THREADS]
    for kind, count in COUNTS.items():
        for no in range(count + 1):
            rng.shuffle(cells)
            for case, n in cells:
                arms = ["a", "b"]
                rng.shuffle(arms)
                for place, arm in enumerate(arms):
                    yield kind, no, case, n, place, arm


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def observe_host():
    fields = {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree", "Hugepagesize", "AnonHugePages"}
    memory = {k: int(v.split()[0]) for k, v in
              (s.split(":", 1) for s in Path("/proc/meminfo").read_text().splitlines()) if k in fields}
    return dict(date=utc(), load_1_5_15=os.getloadavg(), memory_kib=memory)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("block", choices=SEEDS)
    p.add_argument("out", type=Path)
    for name in ("repo", "before", "after", "time"):
        p.add_argument("--" + name, required=True, type=Path)
    for name in ("base", "tip"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--cpus", default="26,28,30,32,34,36,38,40")
    p.add_argument("--observer", type=int, default=44)
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    label = args.block
    block = args.out / (label + ".jsonl")
    trace = args.out / (label + ".host.jsonl")
    require(args.resume == block.exists() == trace.exists(), "use --resume only with a checked prefix")
    args.out.mkdir(exist_ok=True, parents=True)
    cpus = list(map(int, args.cpus.split(",")))
    host = configuration(cpus, args.observer)
    meter = args.repo / "scripts/jsonl_first_result.py"
    sources = [meter, HERE / "paired.py", HERE / "fixtures.py", HERE / "repeat.py"]
    timer = args.time.resolve(strict=True)

    def builds():
        return dict(before=identity(args.repo, args.base, args.before), after=identity(args.repo, args.tip, args.after))

    def hashes():
        require(sha(timer) == TIMER, "GNU time")
        return {s.name: sha(s) for s in sources}

    inputs, scripts = builds(), hashes()
    aa = label.startswith("aa")
    paths = {"a": args.before.resolve(), "b": (args.before if aa else args.after).resolve()}
    plan = args.out / "noise.json"
    noise = None if aa else sha(plan)
    if not aa:
        prereq = json.loads(plan.read_bytes())
        require(prereq["scripts"] == scripts and prereq["host"] == host and prereq["programs"] == inputs
                and set(prereq["raw"]) == {"aa1", "aa2"}, "separate calibration on identical inputs")
        for b, digest in prereq["raw"].items():
            prior = args.out / (b + ".jsonl")
            require(sha(prior) == digest, b)
            with prior.open("rb") as f:
                require(sum(1 for _ in f) == N + 1, b)
    observer = runpy.run_path(str(meter))
    with tempfile.TemporaryDirectory() as tmp, trace.open("a" if args.resume else "x") as log:
        folder = Path(tmp)
        files = fixtures(folder)
        header = dict(block=label, programs=inputs, host=host, scripts=scripts, seed=SEEDS[label],
                      files=files, timer=TIMER, noise=noise, policy="a=before, b=before on A/A or after on A/B",
                      commands={f"{c}.{n}": command(c, n) for c in CASES for n in THREADS})
        skip = 0
        if args.resume:
            with block.open("rb") as f:
                previous = json.loads(next(f))
                previous.pop("date")
                require(header == previous, "header changed")
                for line, planned in zip(f, schedule(label)):
                    *key, event = json.loads(line)
                    require(line.endswith(b"\n") and tuple(key) == planned, "incomplete observation")
                    validate(event, key[0], expected(key[2], files))
                    skip += 1
                require(0 < skip < N and not f.read(1), "no outstanding sample")
        def checkpoint(event, completed):
            print(dump(dict(event=event, completed=completed, **observe_host())), file=log, flush=True)
            print(label, event, completed, utc(), flush=True)
        checkpoint("resume" if skip else "start", skip)
        with block.open("a" if args.resume else "x") as out:
            if not skip:
                print(dump(dict(header, date=utc())), file=out, flush=True)
            for idx, key in enumerate(schedule(label)):
                if idx < skip:
                    continue
                kind, repeat, case, n, place, arm = key
                if idx % 600 == 0:
                    checkpoint(kind + "-" + str(repeat), idx)
                if place == 0 and (args.out / "PAUSE").exists():
                    checkpoint("pause", idx)
                    raise SystemExit(75)
                event = trial(paths[arm] / "rjaq", command(case, n), kind, timer, observer,
                              folder, cpus, args.observer)
                print(dump([*key, event]), file=out, flush=True)
                validate(event, kind, expected(case, files))
        require({s.name for s in folder.iterdir()} == set(files), "unexpected files")
        for name, item in files.items():
            require(sha(folder / name) == item["sha256"], name)
        require(builds() == inputs and hashes() == scripts, "inputs changed")
        with block.open("rb") as f:
            require(sum(1 for _ in f) == N + 1, "measurements")
        checkpoint("complete", N)


if __name__ == "__main__":
    main()
