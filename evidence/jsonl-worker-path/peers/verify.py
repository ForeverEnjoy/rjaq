"""Offline validation and tool-by-case results. Requires no peer executable or network."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import runpy
import tempfile
import sys

ROOT = Path(__file__).resolve().parent
S = runpy.run_path(str(ROOT / "survey.py"))
check = S["require"]
sha = S["sha"]
BAD = {"tail", "bad"}
NONPERF = BAD | {"ancestor", "duplicate"}


def eligibility(m, job, row):
    streams = m["streams"]
    source = m["cases"][job["case"]]
    sent = source["input"]["bytes"] if job["mode"] == "pipe" else 0
    out, err = streams[row["stdout"]], streams[row["stderr"]]
    target = source["output"]
    same = (out["bytes"], out["sha256"]) == (target["bytes"], target["sha256"])
    return same and not (row["timeout"] or row["memory"] or row["exit"] or err["bytes"]) and (
        row["output"] == "complete" and row["sent"] == sent)


def label(m, job, row, reference):
    if row["timeout"] or row["memory"]:
        return "L"
    if job["case"] in BAD:
        if not row["exit"]:
            return "S"
        if (row["exit"], row["stdout"], row["stderr"]) == (
                reference["exit"], reference["stdout"], reference["stderr"]):
            return "E"
        if row["stdout"] == reference["stdout"] and m["streams"][row["stderr"]]["bytes"]:
            return "P"
        return "D"
    if row["match"]:
        return "M"
    if row["exit"]:
        return "X" + str(row["exit"])
    if row["stdout"] != reference["stdout"]:
        return "B"
    return "W" if m["streams"][row["stderr"]]["bytes"] else "I"


def validate(repo, generator, folder):
    m = json.loads((folder / "evidence.json").read_bytes())
    inventory = json.loads((repo / S["ARCHIVE"] / "programs.json").read_bytes())
    latest = json.loads((ROOT / "latest.json").read_bytes())
    check(m["hashes"] == S["pinned"](repo, generator), "Replay source drift")
    if "redaction" in m:
        check("?" not in latest["checksums"]["resolved"], "Unexpected signed URL")
    check(m["versions"] == {k: v["version_output"] for k, v in inventory["programs"].items()}, "Version drift")
    for k, v in (inventory["programs"] | inventory["excluded"]).items():
        release, doc = latest[k + ".release"], latest[k + ".docs"]
        check(doc["blob"] == v.get("blob", inventory["supplementary"].get(k, {}).get("blob")), k)
        check(release["url"] == v["latest_check"]["url"] and release["match"] and doc["match"], k)
        if "tag" in release:
            check(release["tag"] == v["tag"], k)
        elif k != "jsonl-cli":
            check(release["resolved"] == v["release"], k)
    check(latest["checksums"]["sha256"] == inventory["programs"]["rjaq"]["formula"]["checksums_sha256"],
          "Published checksums changed")
    with tempfile.TemporaryDirectory() as scratch:
        check(S["cases"](Path(scratch), generator) == m["cases"], "Fixture drift")
    jobs = list(runpy.run_path(str(ROOT / "commands.py"))["jobs"](m["cases"]))
    check(m["jobs"] == jobs, "Argument drift")
    samples = [dict(zip(m["columns"], json.loads(line), strict=True))
               for line in (folder / "samples.jsonl").read_text().splitlines()]
    check(m["seed"] == S["SEED"], "Seed drift")
    rng = random.Random(S["SEED"])
    order = list(range(len(jobs)))
    data, failed, next_row = {}, set(), 0
    for phase in (0, 1):
        rng.shuffle(order)
        repeat = []
        for pos, index in enumerate(order):
            row = samples[next_row]
            next_row += 1
            check((row["job"], row["round"], row["position"]) == (index, phase, pos), ("order", index))
            job = jobs[index]
            check(row["match"] == int(eligibility(m, job, row)), ("result", job))
            if not row["match"]:
                failed.add((index, phase))
            elif job["case"] not in NONPERF:
                repeat.append(index)
            data.setdefault((job["profile"], job["mode"], job["case"]), []).append(row)
        order = repeat
    check(len(data) == len(jobs) and len(samples) == next_row, "Missing or extra result")
    check(failed == {(v["job"], v["phase"]) for v in m["failures"]}, "Missing failure detail")
    columns = ("wide", "events", "short", "whole", "skew", "oversize", "duplicate", "ancestor", "bad", "tail")
    check(set(m["cases"]) == set(columns), "Unexpected workload")
    table = [["profile", "file_mode", *columns]]
    tally = Counter()
    for profile in dict.fromkeys(j["profile"] for j in jobs):
        category = next(j["group"] for j in jobs if j["profile"] == profile and j["mode"] == "file")
        line = [profile, category]
        for name in columns:
            pair = []
            for mode in ("file", "pipe"):
                reference = data["rjaq", mode, name][0]
                if name in BAD:
                    ref = m["streams"][reference["stdout"]]
                    check(reference["exit"] == 5 and ref["sha256"] == sha(b"3\n")
                          and m["streams"][reference["stderr"]]["bytes"] > 0, name)
                else:
                    check(reference["match"], name)
                results = data[profile, mode, name]
                key = jobs[results[0]["job"]]
                statuses = [label(m, key, v, reference) for v in results]
                outcome = ",".join(statuses) if len(set(statuses)) > 1 else statuses[0]
                pair.append(outcome)
                tally[outcome] += 1
            line.append("/".join(pair))
        table.append(line)
    return table, dict(jobs=len(jobs), samples=len(samples), programs=len(m["versions"]),
                       profiles=len(table) - 1, results=dict(tally))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    table, counts = validate(args.repo.resolve(), args.fixtures.resolve(), args.results.resolve())
    print("\n".join("\t".join(line) for line in table))
    print(json.dumps(counts, sort_keys=True), file=sys.stderr)
