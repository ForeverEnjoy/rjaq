"""Generate the #870 input and a fixed-width repeated sibling workload."""
import hashlib
import json
from pathlib import Path
import sys


def events(i):
    return dict(id=i, model=("a10", "b20", "c30", "d40")[i % 4],
                status=503 if i % 13 == 0 else (404 if i % 7 == 0 else 200),
                message=f"test-utf8 数据 {i}\\" + "x" * 240,
                usage=dict(total_tokens=i * 37 % 4093, cost=i % 23))


def generate(root):
    root.mkdir(exist_ok=True, parents=True)
    result = {}
    for name, count in (("events", 40000), ("wide", 8192), ("skew", 8192), ("oversize", 8192)):
        path = root / (name + ".jsonl")
        expected = root / (name + ".out")
        with path.open("wb") as src, expected.open("wb") as dst:
            for i in range(count):
                row = events(i)
                if name == "wide":
                    row["message"] = [{"tag": j, "ok": bool(j % 2), "name": "x" * 20} for j in range(32)]
                if name == "skew" and i % 1024 == 0:
                    row["message"] = "x" * (384 * 1024)
                if name == "oversize" and i == 4096:
                    row["message"] = "x" * (512 * 1024)
                src.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                dst.write(f"{(i * 37) % 4093}\n".encode())
        for p in (path, expected):
            b = p.read_bytes()
            result[p.name] = dict(bytes=len(b), rows=b.count(b"\n"), max_line=max(map(len, b.splitlines(True))),
                                  sha256=hashlib.sha256(b).hexdigest())
    if (result["events.jsonl"]["sha256"] != "9a86cd300f431c06574f48411f90988ea0145c30608f157dcb600fd5ee7a5ed8"
            or result["events.out"]["sha256"] != "e31e871aa42eac1034b558cef808226090ed65e6e324e35095ce1dbf2118fbc5"):
        raise ValueError("unexpected #870 input or answer")
    return result


if __name__ == "__main__":
    print(json.dumps(generate(Path(sys.argv[1])), sort_keys=True, indent=2))
