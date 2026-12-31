"""Check that an escaped duplicate with no selected field rejects the fixed-slice mutation."""
import argparse
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile

from worker_probe import check, digest


def rejection(repo, mutant, root, candidate):
    cli = mutant / "cli"
    trap = mutant / "replay"
    records = {"cli": digest(cli.read_bytes()), "native": digest(trap.read_bytes()),
               "candidate": digest(candidate.read_bytes())}
    test_ids = {name.split("::")[-1]: key for key, name in
                (line.split() for line in (mutant / "native.test-list").read_text().splitlines())}
    for test, expected in [
        ("only_nonempty_worker_paths_project_the_input", 50),
        ("projected_paths_replace_ancestors_and_resume_at_the_last_commit", -signal.SIGILL),
    ]:
        p = subprocess.run([trap, test_ids[test]], cwd=root, capture_output=True, timeout=15)
        check(p.returncode == expected, (test, p.returncode, p.stderr))
        records[test] = p.returncode
    path = root / "stale.jsonl"
    path.write_bytes(b'{"pad":"' + b'x' * 65536 + b'","a":{"n":3}}\n'
                     b'{"a":{"n":1},"\\u0061":{"k":2}}\n{"a":{"n":17}}\n')
    records["input_sha256"] = digest(path.read_bytes())
    outputs = {}
    for build, exe in (("candidate", candidate), ("mutant", cli)):
        for n in (0, 1, 2, 4, 8):
            opts = ["--threads", str(n)] if n else []
            p = subprocess.run([exe, "-c", *opts, ".a.n", path.name], cwd=root, capture_output=True, timeout=15)
            stale = build == "mutant" and n > 1
            check((p.returncode, p.stdout, p.stderr) == (0, b"3\n1\n17\n" if stale else b"3\nnull\n17\n", b""),
                  (build, n, p))
            outputs[f"{build}-{n or 'default'}"] = p.stdout.decode()
    records["stdout"] = outputs
    test = "agent_cli.AgentCLI.test_threads_project_nested_keys_without_committing_a_bad_tail"
    code = ("import sys,unittest,agent_cli; agent_cli.AgentCLI.program=sys.argv[1]; "
            f"unittest.main(module=None,argv=['test','{test}'])")
    for build, exe in (("candidate", candidate), ("mutant", cli)):
        p = subprocess.run([sys.executable, "-B", "-c", code, exe], cwd=repo / "tests",
                           capture_output=True, timeout=30)
        check(p.returncode == int(build == "mutant"), (test, p.returncode, p.stderr))
        if build == "mutant":
            check(b"AssertionError" in p.stderr and b"3\\n1\\n" in p.stderr and b"3\\nnull\\n" in p.stderr, p.stderr)
        records[f"test_{build}"] = p.returncode
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("mutant", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory() as d:
        os.environ["TMPDIR"] = d
        result = rejection(args.repo.resolve(), args.mutant.resolve(), Path(d), args.candidate.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))
