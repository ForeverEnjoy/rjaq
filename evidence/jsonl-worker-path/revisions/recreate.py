"""Replay the source diffs with a temporary index. Never touch the caller's working tree."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="rjaq clone containing the merged #866 commit")
    parser.add_argument("--checkout", type=Path, help="optional new directory for local checkouts")
    parser.add_argument("--local-ids", action="store_true",
                        help="print local commit IDs for the drivers, without creating a branch")
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    data = json.loads((HERE / "sources.json").read_bytes())
    if args.checkout:
        args.checkout.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*argv):
            cmd = ["git", "-C", repo, *argv]
            return subprocess.check_output(cmd, env=env, text=True).strip()

        for phase, both in data["studies"].items():
            parent = data["start"]
            git("read-tree", parent)
            for arm in ("before", "after"):
                name = phase + "-" + arm
                item = both[arm]
                if git("write-tree") != item["parent_tree"]:
                    raise ValueError(f"{name} parent")
                git("apply", "--cached", "--unidiff-zero", "--whitespace=nowarn", str(HERE / item["patch"]))
                tree = git("write-tree")
                if tree != item["tree"]:
                    raise ValueError(f"{name} tree")
                if args.local_ids:
                    parent = git("-c", "user.name=Local replay", "-c", "user.email=replay@example.invalid",
                                 "commit-tree", tree, "-p", parent, "-m", name + " local replay")
                    print(name, tree, parent)
                else:
                    print(name, tree)
                if args.checkout:
                    git("checkout-index", "--all", "--prefix=" + str(args.checkout.resolve() / name) + "/")


if __name__ == "__main__":
    main()
