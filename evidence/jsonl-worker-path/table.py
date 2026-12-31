"""Create one row per measured cell. Positive differences mean B exceeded A."""
import csv
import json
from pathlib import Path
import sys

metrics = ("mib_s", "wall_ms", "wall_p95_ms", "cpu_ms", "exit_ms", "first_ms", "first_p95_ms",
           "rss_kib", "rss_max_kib")
responses = ("first_ms", "first_p95_ms", "rss_kib")


def render(name):
    data = json.loads(Path(name).read_bytes())
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    fields = ["block", "workload", "threads", "timing_pairs", "rss_pairs"]
    for m in metrics:
        fields.extend([f"{m}_{suffix}" for suffix in ("a", "b", "delta", "pct", "aa_max_abs")])
        if m in responses:
            fields.extend([m + "_material", m + "_decision"])
    fields.extend(["mib_s_ci95_lo_pct", "mib_s_ci95_hi_pct", "mib_s_clears_noise"])
    writer.writerow(fields)
    used = set()
    for label in ("aa1", "aa2", "ab1", "ab2"):
        control = label.startswith("aa")
        for case in ("wide", "events", "whole", "short", "skew", "oversize"):
            for threads in (0, 1, 2, 4, 8):
                key = f"{case}.{threads}"
                row = data["blocks"][label][key]
                used.add((label, key))
                counts = [1000, 30] if "repeat.py" in data["scripts"] else [100, 15]
                cells = [label, case, threads or "default", *counts]
                for m in metrics:
                    cells.extend([row["a"][m], row["b"][m], row["delta"][m], 100 * row["relative"][m],
                                  data["noise"][key][m]["absolute"]])
                    if m in responses:
                        floor = 128 if m == "rss_kib" else .2
                        cells.extend([max(.05 * row["a"][m], floor),
                                      "calibration" if control else row["checks"][m]])
                cells.extend([100 * x for x in row["throughput_ci95"]] if "throughput_ci95" in row else ["", ""])
                cells.append("calibration" if control else row["throughput_clears_noise"])
                if len(cells) != len(fields):
                    raise ValueError(key)
                writer.writerow([format(v, ".8f") if type(v) is float else v for v in cells])
    if len(used) != 120 or len(used) != sum(map(len, data["blocks"].values())):
        raise ValueError("inventory")


if __name__ == "__main__":
    render(sys.argv[1])
