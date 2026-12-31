"""Connect the four reconstructed source trees, dispatch traces and timing records."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def check(ok, context):
    if not ok:
        raise ValueError(context)


def read(path):
    with (HERE / path).open("rb") as source:
        return json.loads(next(source)) if str(path).endswith(".jsonl") else json.load(source)


def checkpoints(block, began):
    path = HERE / "repeat" / (block + ".host.jsonl")
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    check(rows[0]["event"] == "start" and rows[0]["completed"] == 0, block)
    check(rows[-1]["event"] == "complete" and rows[-1]["completed"] == 61920, block)
    dates = [datetime.datetime.fromisoformat(r["date"]) for r in rows]
    check(dates == sorted(dates) and dates[0] <= datetime.datetime.fromisoformat(began) <= dates[-1], block)
    observed = set()
    stops = []
    last = 0
    for i, row in enumerate(rows):
        n = row["completed"]
        event = row["event"]
        check(last <= n <= 61920 and n % 2 == 0, (event, n))
        last = n
        if event == "pause":
            check(rows[i + 1]["event"] == "resume" and rows[i + 1]["completed"] == n, "pause")
            stops.append(n)
        elif event == "resume":
            check(i and rows[i - 1]["event"] == "pause", "resume")
        elif i not in (0, len(rows) - 1):
            kind, start = ("time", 0) if n < 60060 else ("rss", 60060)
            check(event == f"{kind}-{(n - start) // 60}", (n, event))
            observed.add(n)
    check(observed == set(range(0, 61920, 600)), block)
    print(block, "paired boundaries paused at", stops)


def verify(repo, phases):
    records = read("builds.json")
    sources = read("revisions/sources.json")["studies"]
    prefix = read("interrupted/ab1.jsonl")
    original = read("original/all.json")
    for key in ("programs", "host", "scripts", "files", "commands", "timer", "policy"):
        check(prefix[key] == original[key], "interrupted " + key)
    commits = (HERE / "commits").read_text().split()
    for phase in phases:
        study = read(phase + "/all.json")
        if phase == "repeat":
            for block in ("aa1", "aa2", "ab1", "ab2"):
                checkpoints(block, study["starts"][block])
            check(study["files"] == original["files"] and study["commands"] == original["commands"],
                  "measurements changed")
        for idx, side in enumerate(("before", "after")):
            src = sources[phase][side]
            timing = study["programs"][side]
            build = records[phase][side]
            tree, commit = src["tree"], src["commit"]
            check(tree == build["tree"] == timing["tree"], (phase, side, "tree"))
            check(commit == build["sha"] == timing["commit"], (phase, side, "commit"))
            check(build["cli"] == timing["rjaq"]["sha256"] == timing["rjaq"]["verdict"], "CLI")
            harness = timing["rjaq_test_harness"]
            check(build["harness"] == harness["sha256"] == harness["verdict"], "harness")
            for path, expected in (("BUILD.bazel", b"table_space = 192 * 1024 * 1024,"),
                                   ("scripts/setup.sh", b"revision=3237c1496bb7566637d2bacf51c67d8c984d4e56"),
                                   (".bazelversion", b"9.3.1")):
                file = subprocess.check_output(["git", "-C", repo, "show", tree + ":" + path])
                check(expected in file, path)
            sampler = subprocess.check_output(["git", "-C", repo, "show", tree + ":scripts/jsonl_first_result.py"])
            check(hashlib.sha256(sampler).hexdigest() == study["scripts"]["jsonl_first_result.py"], "sampler")
            if phase == "original":
                check(commits[2 * idx:2 * idx + 2] == [commit, tree], "probe revisions")
                probe = read("probes.jsonl")["executables"][side]
                pipe = read("stream.jsonl")["executables"][side]
                check(probe["cli"] == pipe["cli"] == build["cli"], side)
                check(probe["counter"] == pipe["replay"] != build["cli"], "observer")
            else:
                probe = read("serial/loops.jsonl")["executables"][side]
                check(probe["cli"] == probe["verdict"] == build["cli"] != probe["observer"], side)
                check(probe["tree"] == tree and probe["commit"] == commit, side)
            print(phase, side, commit, build["cli"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    verify(parser.parse_args().repo, ("original", "repeat"))
