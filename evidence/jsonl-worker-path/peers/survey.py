"""Untimed peer qualification, preserving the host sampler's raw telemetry for auditing."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import runpy
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ARCHIVE = Path("docs/benchmarks/jsonl-threads/peers")
LATENCY = "scripts/jsonl_first_result.py"
SEED = 871


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def cases(folder, generator):
    make = runpy.run_path(str(generator))["generate"]
    make(folder)
    cases = {}

    def add(case, name, query, src, out):
        def save(path, data):
            if (folder / path).exists():
                require((folder / path).read_bytes() == data, path)
            else:
                (folder / path).write_bytes(data)
            return dict(path=path, bytes=len(data), sha256=sha(data), lines=data.count(b"\n"))
        cases[case] = dict(filter=query, input=save(name + ".jsonl", src), output=save(case + ".out", out))

    for name in ("wide", "events", "skew", "oversize"):
        src = (folder / (name + ".jsonl")).read_bytes()
        out = (folder / (name + ".out")).read_bytes()
        add(name, name, ".usage.total_tokens", src, out)
        if name == "events":
            add("whole", name, ".", src, src)
    short = b"".join(b'{"n":%d}\n' % i for i in range(16384))
    add("short", "short", ".", short, short)
    add("duplicate", "duplicate", ".n", b'{"n":1,"\\u006e":3}\n', b"3\n")
    add("ancestor", "ancestor", ".a.n", b'{"a":{"n":1},"\\u0061":{"k":2}}\n', b"null\n")
    add("bad", "bad", ".n", b'{"n":3}\n{"n":2,"ok":true,"tail":[1,]}\n{"n":17}\n', b"3\n")
    add("tail", "tail", ".a.n", b'{"a":{"n":3}}\n{"a":{"n":1},"x":[1,]}\n{"a":{"n":17}}\n', b"3\n")
    return cases


def pinned(repo, generator):
    sources = (ROOT / "survey.py", ROOT / "commands.py", ROOT / "latest.json")
    previous = ["run.py", "identity.py", "commands.py", "meter.py", "programs.json"]
    return ({p.name: sha(p.read_bytes()) for p in sources} | {"fixtures.py": sha(generator.read_bytes())} |
            {str(ARCHIVE / k): sha((repo / ARCHIVE / k).read_bytes()) for k in previous} |
            {LATENCY: sha((repo / LATENCY).read_bytes())})


def run(paths, repo, generator, dest):
    require(__debug__, "Invoke without -O")
    dest.mkdir(parents=True, exist_ok=False)
    bench = runpy.run_path(str(repo / ARCHIVE / "run.py"))
    host, meter = bench["IDENTITY"], bench["METER"]
    host["isolate"]()
    info = json.loads((repo / ARCHIVE / "programs.json").read_bytes())
    tools = info["programs"]
    require(all(entry.get("match") for entry in json.loads((ROOT / "latest.json").read_bytes()).values()),
            "Release or documentation drift")
    cpus = bench["affinity"](sorted(os.sched_getaffinity(0)))
    require(len(cpus) == len({(x["package"], x["core"]) for x in cpus}) == 4, cpus)
    for key in ("GOMAXPROCS", "RAYON_NUM_THREADS", "OMP_NUM_THREADS", "POLARS_MAX_THREADS"):
        meter["ENV"][key] = "4"
    for key, path in (("python", sys.executable), ("gnu_time", paths["time"]), ("prlimit", "/usr/bin/prlimit")):
        require(host["file_sha"](path) == info[key]["sha256"], key)
    host["files"](paths, tools)
    versions = {k: host["verify_version"](paths, k, v) for k, v in tools.items()}
    collect = runpy.run_path(str(repo / LATENCY))["collect"]
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        data = Path(scratch).resolve()
        specs = cases(data, generator)
        jobs = list(runpy.run_path(str(ROOT / "commands.py"))["jobs"](specs))
        require(set(j["program"] for j in jobs) == set(tools), "Program inventory changed")
        streams = []
        ctx = paths, specs, jobs, streams, data, collect
        model = next(row.split(":", 1)[1].strip() for row in Path("/proc/cpuinfo").read_text().splitlines()
                     if row.startswith("model name"))
        log = dict(start=now(), cpu_model=model, cpus=cpus, system=platform.system(), kernel=platform.release(),
                   architecture=platform.machine(), python=platform.python_version(), seed=SEED, env=meter["ENV"],
                   limits=[meter["MAX_NS"], meter["MAX_KIB"]], versions=versions, hashes=pinned(repo, generator),
                   cases=specs, jobs=jobs, columns=bench["COLUMNS"], streams=streams, failures=[])
        rng = random.Random(SEED)
        order = list(range(len(jobs)))
        with (dest / "samples.jsonl").open("x") as out:
            for phase in (0, 1):
                rng.shuffle(order)
                matched = []
                for pos, index in enumerate(order):
                    job = jobs[index]
                    row, detail = bench["sample"](ctx, index, phase, pos)
                    if detail:
                        log["failures"].append(dict(job=index, phase=phase, **detail))
                    if row[-1] and job["case"] not in ("bad", "tail", "ancestor", "duplicate"):
                        matched.append(index)
                    print(json.dumps(row, separators=(",", ":")), file=out, flush=True)
                    if pos % 50 == 0:
                        print(phase, pos, len(order), now(), flush=True)
                        (dest / "progress.json").write_text(json.dumps(log, ensure_ascii=False))
                order = matched
        host["files"](paths, tools)
        require(log["hashes"] == pinned(repo, generator), "Inputs changed during replay")
        log["finish"] = now()
        (dest / "evidence.json").write_text(json.dumps(log, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("paths", "repo", "fixtures", "dest"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(json.loads(args.paths.read_bytes()), args.repo.resolve(), args.fixtures.resolve(), args.dest.resolve())
