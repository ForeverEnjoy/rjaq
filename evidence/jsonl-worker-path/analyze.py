"""Check every warmup and measured run and report the four blocks separately."""
import argparse
import collections
import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import tempfile

import paired
from paired import CASES, THREADS, TIMER, command, dump, expected, fixtures, require, sha, validate

STUDY = paired

HERE = Path(__file__).resolve().parent
AA = ("aa1", "aa2")
AB = ("ab1", "ab2")
KEYS = [f"{case}.{n}" for case in CASES for n in THREADS]
RESPONSES = ("first_ms", "first_p95_ms", "rss_kib")
METRICS = ("mib_s", "wall_ms", "wall_p95_ms", *RESPONSES, "rss_max_kib", "cpu_ms", "exit_ms")


def quantile(xs, p):
    return sorted(xs)[math.ceil(len(xs) * p) - 1]


def read(out, label, files):
    raw = out / (label + ".jsonl")
    opener = raw.open if raw.exists() else lambda mode: gzip.open(str(raw) + ".gz", mode)
    checks = hashlib.sha256()
    values = collections.defaultdict(list)
    with opener("rb") as f:
        first = next(f)
        checks.update(first)
        h = json.loads(first)
        require(h["block"] == label and h["seed"] == STUDY.SEEDS[label] and h["timer"] == TIMER, label)
        require(h["files"] == files, "fixtures")
        require(h["commands"] == {f"{c}.{n}": command(c, n) for c in CASES for n in THREADS}, "argv")
        require(h["scripts"]["paired.py"] == sha(HERE / "paired.py")
                and h["scripts"]["fixtures.py"] == sha(HERE / "fixtures.py"), "scripts")
        if STUDY is not paired:
            require(h["scripts"]["repeat.py"] == sha(HERE / "repeat.py"), "repeat driver")
        require(h["noise"] == (None if label in AA else sha(out / "noise.json")), "calibration")
        programs = h["programs"]
        require(set(programs) == {"before", "after"}, "programs")
        for info in programs.values():
            for name in ("rjaq", "rjaq_test_harness"):
                require(info[name]["sha256"] == info[name]["verdict"], "verdict")
        require(programs["before"]["rjaq"] != programs["after"]["rjaq"], "builds")
        count = 0
        for plan in STUDY.schedule(label):
            line = next(f)
            checks.update(line)
            *key, trial = json.loads(line)
            require(tuple(key) == plan, (count, key, plan))
            kind, number, case, requested, order, side = key
            validate(trial, kind, expected(case, files))
            require(trial["trailing_bytes"] == 0 and trial["user_us"] >= 0 and trial["system_us"] >= 0, key)
            count += 1
            if number:
                values[f"{case}.{requested}", kind, side].append(trial)
        require(count == getattr(STUDY, "N", 7020) and not f.read(1), "block length")
    return h, values, checks.hexdigest()


def summary(timing, resident, size):
    counts = getattr(STUDY, "COUNTS", {"time": 100, "rss": 15})
    require(len(timing) == counts["time"] and len(resident) == counts["rss"], "sample count")
    total = [s["wall_ns"] / 1e6 for s in timing]
    first = [s["first_record_ns"] / 1e6 for s in timing]
    cpu = [(s["user_us"] + s["system_us"]) / 1e3 for s in timing]
    rss = [s["peak_kib"] for s in resident]
    med = statistics.median
    return dict(mib_s=size / 2**20 * 1000 / med(total), wall_ms=med(total), wall_p95_ms=quantile(total, .95),
                first_ms=med(first), first_p95_ms=quantile(first, .95), rss_kib=med(rss), rss_max_kib=max(rss),
                cpu_ms=med(cpu), exit_ms=med(s["exit_ns"] / 1e6 for s in timing))


def interval(a, b, seed):
    # Resample paired rounds. These are within-block descriptive intervals.
    rng = random.Random(seed)
    x = [s["wall_ns"] for s in a]
    y = [s["wall_ns"] for s in b]
    deltas = []
    for _ in range(5000):
        sample = rng.choices(range(len(x)), k=len(x))
        deltas.append(statistics.median(x[i] for i in sample) / statistics.median(y[i] for i in sample) - 1)
    return [quantile(deltas, p) for p in (.025, .975)]


def blocks(out, labels):
    with tempfile.TemporaryDirectory() as tmp:
        files = fixtures(Path(tmp))
    common = {}
    raw = {}
    start = {}
    tables = {}
    for label in labels:
        h, values, raw[label] = read(out, label, files)
        info = {k: h[k] for k in ("host", "programs", "scripts", "timer", "files", "commands", "policy")}
        require(not common or info == common, "different measurement inputs")
        common = info
        start[label] = h["date"]
        entries = tables[label] = {}
        for idx, key in enumerate(KEYS):
            size = files[h["commands"][key][-1]]["bytes"]
            a, b = (summary(values[key, "time", s], values[key, "rss", s], size) for s in "ab")
            delta = {m: b[m] - a[m] for m in METRICS}
            change = {m: delta[m] / a[m] for m in METRICS}
            entries[key] = dict(a=a, b=b, delta=delta, relative=change)
            if key == "wide.4":
                entries[key]["throughput_ci95"] = interval(values[key, "time", "a"], values[key, "time", "b"],
                                                           STUDY.SEEDS[label] * 100 + idx)
    dates = [datetime.datetime.fromisoformat(start[k]) for k in labels]
    require(dates == sorted(set(dates)), "chronology")
    return dict(common, raw=raw, starts=start, blocks=tables)


def calibration(data):
    def noise(key, field, m):
        return max(abs(data["blocks"][b][key][field][m]) for b in AA)
    return {key: {m: dict(absolute=noise(key, "delta", m), fraction=noise(key, "relative", m))
                  for m in METRICS} for key in KEYS}


def verify_or_write(path, data):
    encoded = (dump(data) + "\n").encode()
    if path.exists():
        require(path.read_bytes() == encoded, f"summary changed: {path.name}")
    else:
        with path.open("xb") as f:
            f.write(encoded)
    print(path.name, sha(path))


def adjudicate(row, noise):
    checks = {}
    for m in RESPONSES:
        limit = max(.05 * row["a"][m], 128 if m == "rss_kib" else .2)
        observed = noise[m]["absolute"]
        if row["delta"][m] > max(observed, limit):
            checks[m] = "regression"
        elif observed >= limit:
            checks[m] = "inconclusive"
        else:
            checks[m] = "within"
    gain = row["delta"]["mib_s"] > max(.05 * row["a"]["mib_s"], noise["mib_s"]["absolute"])
    if "throughput_ci95" in row:
        gain = gain and row["throughput_ci95"][0] > 0
    return dict(checks=checks, throughput_clears_noise=gain)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("noise", "all"))
    p.add_argument("out", type=Path)
    p.add_argument("--repeat", action="store_true")
    args = p.parse_args()
    global STUDY
    if args.repeat:
        import repeat
        STUDY = repeat
    needed = AA if args.phase == "noise" else AA + AB
    data = blocks(args.out, needed)
    noise = calibration(data)
    aa = dict(data, noise=noise)
    for k in ("raw", "starts", "blocks"):
        aa[k] = {label: data[k][label] for label in AA}
    verify_or_write(args.out / "noise.json", aa)
    if args.phase == "all":
        for label in AB:
            cells = data["blocks"][label]
            for key in KEYS:
                cells[key].update(adjudicate(cells[key], noise[key]))
        verify_or_write(args.out / "all.json", dict(data, noise=noise))
    for label in needed:
        print(label, dump(data["blocks"][label]["wide.4"]))


if __name__ == "__main__":
    main()
