"""Lossless JSONL storage. Only identical output and status fields share a dictionary."""
import argparse
import hashlib
import json
from pathlib import Path

FIXED = ["output", "status", "stderr", "stdout", "timed_out", "trailing_bytes"]
KEY = ["phase", "round", "workload", "threads", "position", "arm"]


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def length(header):
    return 61920 if "repeat.py" in header["scripts"] else 7020


def pack(src, dest):
    fields = {}
    constants = {}
    rows = []
    raw = hashlib.sha256()
    with src.open("rb") as f:
        header = next(f)
        raw.update(header)
        for i, line in enumerate(f, 1):
            raw.update(line)
            *label, data = json.loads(line)
            kind, _, case, _, _, _ = label
            shared = {k: data.pop(k) for k in FIXED}
            names = sorted(data)
            if constants.setdefault(case, shared) != shared or fields.setdefault(kind, names) != names:
                raise ValueError(f"field mismatch at {i}")
            rows.append([*label, *(data[k] for k in names)])
    if len(rows) != length(json.loads(header)):
        raise ValueError("incomplete block")
    meta = dict(header=json.loads(header), fields=fields, columns=KEY, constant_fields=constants,
                original_sha256=raw.hexdigest())
    with dest.open("xb") as f:
        f.write(encode(meta))
        for row in rows:
            f.write(encode(row))


def expand(src, dest):
    digest = hashlib.sha256()
    with src.open("rb") as f:
        meta = json.loads(next(f))
        if meta["columns"] != KEY:
            raise ValueError("column order")
        lines = [encode(meta["header"])]
        for line in f:
            row = json.loads(line)
            label = row[:len(KEY)]
            data = dict(zip(meta["fields"][row[0]], row[len(KEY):], strict=True))
            lines.append(encode([*label, data | meta["constant_fields"][row[2]]]))
    for line in lines:
        digest.update(line)
    if len(lines) != length(meta["header"]) + 1 or digest.hexdigest() != meta["original_sha256"]:
        raise ValueError(f"{src} does not reconstruct the original block")
    with dest.open("xb") as f:
        f.writelines(lines)
    print(src.name, digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pack", "expand"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("labels", nargs="*", default=["aa1", "aa2", "ab1", "ab2"])
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    for block in args.labels:
        name = block + ".jsonl"
        (pack if args.mode == "pack" else expand)(args.source / name, args.destination / name)
