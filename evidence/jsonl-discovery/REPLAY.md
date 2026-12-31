# Reproduce the range measurements

English | [简体中文](REPLAY.zh-CN.md)

## Check the saved observations offline

From this directory on Linux, with Bash, GNU coreutils, and Python 3.11 or newer, run

```bash
bash verify.sh
```

This verifies both manifests, regenerates inputs, checks offsets and counter observations, reconstructs all timing medians, and checks the command-line controls and peer tables. It needs no network or third-party binaries. The included files provide consistency checks. They cannot authenticate a remote executable or repeat a proof on their own.

The public data replaces the absolute input filenames in stored driver diagnostics with their basenames. The live comparisons checked both complete streams before this change. The original driver README is preserved as [run-readme.txt](adapter/run-readme.txt) for the source digest. The two verdict logs and calibration record use `$EXECROOT`, `$RATTLE_ROOT` and `$ADAPTER` in place of local prefixes. [patches.json](adapter/patches.json) holds the exact UTF-8 contents of three unified diffs, keyed by filename. The driver build regenerates the first two from source. Calibration regenerates the third. To extract copies without building, use

```bash
python3 -IBS - <<'PY'
import json, pathlib, tempfile
out = pathlib.Path(tempfile.mkdtemp())
for name, text in json.loads(pathlib.Path("adapter/patches.json").read_text()).items():
    assert name in ("plain.patch", "count.patch", "all-control.patch")
    (out / name).write_bytes(text.encode())
print(out)
PY
```

## Rebuild and remeasure

Use a clean Linux x86-64 checkout of the exact revision in [build.json](build.json) with the pinned project setup. Build the CLI and test harness with Rattle proofs following the [contribution instructions](../../CONTRIBUTING.md). The recorded main run used the proof-checked binaries, all 453 native tests, standalone and scale checks, the differential and planner suites, forward and same-build upgrade checks, pinned upstream and stable comparisons. The stable asset and formula are identified in [programs.json](peers/programs.json).

Use a scratch copy so the archived records stay unchanged. Example setup from the evidence directory follows. Supply absolute paths for the checkout, verified release and GNU time. Choose a logical CPU allowed by the host.

```bash
set -euo pipefail
repo=/absolute/path/to/rjaq
released_cli=/absolute/path/to/rjaq-linux-x86_64
timer=/absolute/path/to/gnu-time
cpu=46
test "$(git -C "$repo" rev-parse HEAD)" = 7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0
cmp "$repo/bazel-bin/rjaq" "$repo/bazel-bin/rjaq.verdict"
cmp "$repo/bazel-bin/rjaq_test_harness" "$repo/bazel-bin/rjaq_test_harness.verdict"
sha256sum "$released_cli" "$repo/bazel-bin/rjaq" "$timer"
scratch=$(mktemp -d)
cp -R . "$scratch/evidence"
cd "$scratch/evidence"
python3 -IBS generate.py data
fixtures="$PWD/data"
execroot=$(cd "$repo" && bazel info execution_root)
base="$execroot/bazel-out/k8-fastbuild/bin/external/rattle+"
export RATTLE_BIN="$base/rattle"
export RATTLE_LIBRARY="$base/library"
(
  cd adapter
  bash build.sh "$repo"
  python3 calibrate.py "$fixtures"
  python3 verdict.py "$execroot" plain count --threads 4
  python3 check.py "$fixtures" --reference "$released_cli" --verdict --json checks-release-new.json
  python3 check.py "$fixtures" --reference "$repo/bazel-bin/rjaq" --verdict --json checks-main-new.json
)
taskset -c "$cpu" python3 -IBS controls.py --stable "$released_cli" \
  --current "$repo/bazel-bin/rjaq" --out controls-new.json
taskset -c "$cpu" python3 -IBS compare.py --stable "$released_cli" \
  --current "$repo/bazel-bin/rjaq" --timer "$timer" --out timing-new.json
```

Compare digests with [timing.json](timing.json) and [the adapter identities](adapter/identities.json). The driver resolves the timer argument to one executable path, passes it to the shared [measurement code](peers/meter.py) and checks that same file before and after timing. Elapsed time uses a monotonic clock around the launched process. GNU time supplies peak RSS and block counts. The timeout is 120 seconds. The monitor samples the direct tool process at 50 ms intervals against a 4 GiB RSS threshold and checks the final peak. This polling threshold is not a hard memory limit.

Every round shuffles 20 combinations with one generator seeded with 711. Round 0 is the warm-up. Each of the 120 calls retains its own elapsed time, RSS, block counts, exit state and stream digests. All 72 adapter calls also checked byte and record progress immediately. The detailed `stats` field saves the last matching record for each of 12 input and driver pairs. Counter and trace runs were separate. No sizes or measured times were used to choose which rows to keep.

The [adapter instructions](adapter/README.md) explain the three modes, what gets counted, and the test-only positive control. The [peer survey](peers/README.md) has its own run order, exclusions, commands, release checks and raw sample verifier.

The new main measurements include all 360 calls across 3 complete runs. The command above replays 1 run. Repeat it twice with distinct output paths and use the 3 filenames in [aggregate.py](aggregate.py) to recompute the pooled results. Only warm-ups are excluded.
