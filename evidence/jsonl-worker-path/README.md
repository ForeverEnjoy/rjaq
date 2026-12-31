# Paired measurements of path projection in JSONL workers

English · [简体中文](README.zh-CN.md)

**Keep the current reader for [#871](https://github.com/Constantine3/rjaq/issues/871).** On the predeclared four-worker wide input, projection improved throughput by 0.70% and 0.95% in the original blocks and 0.48% and 0.42% in the independent repeat. All four fell short of the 5% target. The two tables below show that primary workload. Their headings link to all inputs, worker settings, absolute and relative changes, calibration and decisions.

The repeat baseline and [the merge of #867](https://github.com/Constantine3/rjaq/commit/24dab82856d18eec38925e820236a2bc7608df76) have the same Git tree, `2d27aeff79c210b4819807d9ccccc076ca145b3c`. Both arms include its serial record loop. The candidate is available as an experimental patch for reproduction.

## [Initial study](original/cells.tsv)

| Block | Median MiB/s A → B | Change [paired interval] | First complete line P50 | First complete line P95 | Median peak RSS | Throughput |
| --- | ---: | ---: | --- | --- | --- | --- |
| AA1 | 101.789 → 101.555 | -0.230% [-1.473%, +0.707%] | -0.0133 ms (-0.25%) | -2.0953 ms (-24.91%) | -16 KiB (-0.45%) | calibration |
| AA2 | 100.469 → 99.738 | -0.728% [-2.593%, +1.299%] | +0.1084 ms (+2.01%) | +1.0897 ms (+12.92%) | -56 KiB (-1.59%) | calibration |
| AB1 | 103.232 → 103.954 | +0.699% [-0.041%, +1.704%] | -0.0569 ms (-1.07%), within | +1.3885 ms (+19.51%), inconclusive | -32 KiB (-0.92%), within | misses |
| AB2 | 103.887 → 104.874 | +0.950% [+0.132%, +1.785%] | -0.0821 ms (-1.56%), within | -1.2618 ms (-16.16%), inconclusive | -20 KiB (-0.58%), within | misses |

The two calibration blocks differed between arms by up to 0.731 MiB/s, 0.1084 ms at P50, 2.0953 ms at P95 and 56 KiB in median peak RSS.

- AB1 had 60 checks within the limit, 23 inconclusive and 7 flagged across 30 cells. Flagged cells were `events.2` first_p95_ms, `events.8` first_p95_ms, `oversize.2` first_p95_ms, `short.1` first_p95_ms, `short.4` first_p95_ms, `whole.2` first_p95_ms, `wide.8` first_p95_ms.
- AB2 had 61 checks within the limit, 29 inconclusive and 0 flagged across 30 cells.

The throughput screen passed twice for `events.2`, `skew.2`, `oversize.2`.
No cell cleared the throughput screen twice with all three latency and memory checks within the limit in both blocks.

## [Independent repeat](repeat/cells.tsv)

| Block | Median MiB/s A → B | Change [paired interval] | First complete line P50 | First complete line P95 | Median peak RSS | Throughput |
| --- | ---: | ---: | --- | --- | --- | --- |
| AA1 | 102.601 → 102.631 | +0.030% [-0.101%, +0.174%] | +0.0136 ms (+0.26%) | +0.1618 ms (+2.85%) | +12 KiB (+0.35%) | calibration |
| AA2 | 102.523 → 102.551 | +0.027% [-0.118%, +0.164%] | -0.0042 ms (-0.08%) | -0.0310 ms (-0.54%) | +20 KiB (+0.58%) | calibration |
| AB1 | 102.539 → 103.029 | +0.477% [+0.378%, +0.635%] | -0.0052 ms (-0.10%), within | -0.2672 ms (-4.46%), within | -48 KiB (-1.40%), within | misses |
| AB2 | 102.710 → 103.141 | +0.419% [+0.268%, +0.555%] | -0.0209 ms (-0.40%), within | -0.2330 ms (-3.86%), within | -34 KiB (-0.99%), within | misses |

The two calibration blocks differed between arms by up to 0.031 MiB/s, 0.0136 ms at P50, 0.1618 ms at P95 and 20 KiB in median peak RSS.

- AB1 had 90 checks within the limit, 0 inconclusive and 0 flagged across 30 cells.
- AB2 had 90 checks within the limit, 0 inconclusive and 0 flagged across 30 cells.

The throughput screen passed twice for `events.2`, `skew.2`.
The full screen including latency and memory passed twice for `events.2`, `skew.2`.

## What changed with the workload

On the wide four-worker path, the [instrumented run](method.md) counted 843,776 → 16,384 object member writes. The small throughput difference in the uninstrumented runs shows how little that reduction changed total runtime on this workload. The original first-line P95 changed direction between blocks, with A/A variation large enough to hide a material change. Both repeat blocks had lower first-line P95 and median peak RSS. We keep those observations separate because the schedule, sample size, background build activity and serial implementation changed together.

On the 40,000 events at two workers, throughput rose 10.39% and 10.82% originally. First-line P95 crossed the limit once and was inconclusive once. The repeat gained 8.01% and 8.30%, with all three latency and memory checks within limits. The other two-worker gain in both repeat blocks was the skewed input at 6.69% and 6.79%. At four workers the same events gained 1.95% and 1.62%, and whole rows gained 0.16% and 0.18%. These secondary results do not change the primary decision.

## Design and limitations

The [predeclared comparison](protocol.txt) runs `-c --threads 4 .usage.total_tokens` on the [wide input](fixtures.py). Each of 8,192 rows contains an unrelated sibling array of 32 objects. The other cases cover the 40,000 events from [#870](https://github.com/Constantine3/rjaq/issues/870), whole rows, short rows, skew and one oversized row. The 30 cells use the default thread setting, 1, 2, 4 and 8. The two 512 KiB limits stay in effect. The [dispatch observations](method.md) cover avoided writes, handoff, malformed input, duplicate keys, blocked pipes, failing sinks and comparisons with published tools.

Each series has two independent A/A blocks using the baseline on both sides. Each subsequent A/B block runs the baseline as A and the candidate as B. A seeded shuffle selects the order of cells and the order of the two adjacent invocations in each pair. Time and RSS use separate processes. Each phase starts with a warm-up pair in each cell. A positive difference means B is larger. Throughput uses input MiB divided by median elapsed seconds. First-line P95 uses the observation at rank `ceil(0.95 × n)`. CPU time, exit time, wall P95 and maximum RSS are also in the tables.

- Each metric has its own noise estimate for each cell and series, the larger absolute A/A difference. A throughput gain must exceed both that difference and 5% of A. On the primary case, the lower bound of the paired interval must exceed zero. The reported 95% intervals use 5,000 paired resamples within each block. They do not account for variation between blocks or machines.
- For first-line P50 and P95, material change begins at the larger of 0.2 ms and 5% of A. For median peak RSS, use the larger of 128 KiB and 5% of A. An increase above both the material threshold and noise is flagged. Otherwise, noise at least as large as the threshold makes the comparison inconclusive. “Within” reports only that no increase crossed the threshold under the observed noise.
- The [initial series](original/all.json) uses 100 timing pairs and 15 RSS pairs per cell per block. The [independent repeat](repeat/all.json) uses 1,000 and 30 with a new schedule and new A/A calibration. Including warm-ups, the complete blocks account for 28,080 and 247,680 invocations. We kept local builds out of the repeat. The [repeat driver](repeat.py) also recorded machine load and memory availability in four `*.host.jsonl` files. These are measurements on one machine.
- The original A/B driver exited with status 143 after [2,797 invocations](interrupted/ab1.jsonl). Its [separate summary](interrupted/paired-only.json) uses 1,368 complete pairs after 60 warm-ups. The unmatched A observation from `events.1` in round 46 remains identifiable. The complete study restarted the block with its original seed. No prefix values were added to that block.

## Builds and controls

[Build records](builds.json) include full CLI and harness digests and the local suites. Each executable matched its own Rattle verdict byte for byte. Both candidates change only nonempty object paths on bounded worker slices. The archived patches include two native regressions and the CLI test covering duplicate ancestors and an invalid tail. They leave serial decoding, path recognition, discovery, spilling and the two memory limits in place.

| Series | Arm | Commit | CLI SHA-256 prefix | Harness SHA-256 prefix | Native tests |
| --- | --- | --- | --- | --- | ---: |
| original | A | `52649c33dd60` | `a75efc58121d` | `a0c80e3c3467` | 478 |
| original | B | `9a60cc6b9a23` | `ad4ef0ca7b11` | `d5ad1e6fd288` | 480 |
| repeat | A | `213d41041b0c` | `cb69de53629e` | `59b22037e422` | 481 |
| repeat | B | `16521906c857` | `523aa07b47d1` | `e6f3069d346b` | 483 |

Each comparison shares the evaluator from [#865](https://github.com/Constantine3/rjaq/pull/865) and the 192 MiB CLI reservation from [#866](https://github.com/Constantine3/rjaq/pull/866). Bazel 9.3.1 used batch mode and two build jobs with Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`. Neither timing executable had counters or tracing. Both sides of the repeat use the [#867](https://github.com/Constantine3/rjaq/pull/867) serial loop. In [separate dispatch checks](serial/serial.md), each arm started 12 of 30 cells in serial execution, switched to serial execution in 8 more and finished 10 entirely on workers. Both primary cells ran through the workers. The counts describe those checks. No tracing ran inside the paired study.

## Check the archive offline

Use Python 3.11 or newer, GNU coreutils, Bash and a writable Git clone with the history of [#866](https://github.com/Constantine3/rjaq/commit/0d7d06eb0a364dbdf86526e3bd5e9264428acf69). Run the following from this directory. The script prints the location of the expanded files. It leaves the checkout, index and refs intact. Replaying the four trees writes objects in the clone.

```bash
repo=$(git rev-parse --show-toplevel)
sha256sum --quiet -c SHA256SUMS
bash check.sh "$repo"
```

[check.sh](check.sh) rebuilds the fixtures, checks the peer and serial tables, ties each pair of timing binaries to its independent dispatch records and verifies the randomized order. Shared fields in the raw logs are stored once. [compact.py](compact.py) must recover the exact original bytes, including every warm-up. The replay first recreates each calibration, then both full summaries and the tables. It also rechecks the interrupted prefix separately. This verifies the recorded data. It does not compile the programs, run a fresh benchmark or contact the network.

## Run another measurement

Use a separate clone, the [development prerequisites](../../docs/development.md) and a machine with Linux x86-64, AVX2, unlimited soft limits for address space and data, and at least nine available physical cores. The recorded hosts used an AMD EPYC 7K83, 4 KiB pages and Python 3.13.5. Use the pinned GNU time binary identified by `TIMER` in [paired.py](paired.py). A different executable digest requires a separate study. The wall clock includes process launch, output collection and process exit. The observer times the first complete line from launch and consumes all remaining output.

Set `timer` to the absolute path of that binary. Start with a pristine directory for each series. Set `phase` to `original` or `repeat`. The reconstruction supplies local commit IDs. The four checked tree IDs in [sources.json](revisions/sources.json) are independent of those local commit IDs. The build step may download the pinned dependencies. Leave all observers disabled. The archived builds also used repository and disk caches and requested local copies of generated proof and test artifacts.

```bash
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
scratch=$(mktemp -d)
python3 -IBS revisions/recreate.py "$repo" --local-ids > "$scratch/trees"
case "$phase" in
  original) driver=paired.py; flags=() ;;
  repeat) driver=repeat.py; flags=(--repeat) ;;
  *) exit 1 ;;
esac
for side in before after; do
    name="$phase-$side"
    id=$(awk -v name="$name" '$1 == name {print $3}' "$scratch/trees")
    git -C "$repo" worktree add --detach "$scratch/$side" "$id"
    (
        cd "$scratch/$side"
        printf '%s\n' 'startup --batch' 'build --jobs=2' > user.bazelrc
        RJAQ_PREBUILT=1 ./scripts/setup.sh
        bazel test //:rjaq_test --nocache_test_results --test_output=errors
        ./scripts/test.sh --check-native
        for file in rjaq rjaq_test_harness; do
            cmp "bazel-bin/$file" "bazel-bin/$file.verdict"
            sha256sum "bazel-bin/$file"
        done
    )
done
```

After both builds finish, leave the machine free of other local builds. Set `cpus` to eight comma-separated CPU numbers on different cores. Give `observer` another core. The recorded placement was `26,28,30,32,34,36,38,40` and `44`. Each arm inherits the same eight CPUs, including the default and single-thread controls. The driver verifies executable digests before and after each block and checks the two calibration records before starting either comparison.

```bash
out="$scratch/results"
args=(--repo "$scratch/before" --time "$timer" --cpus "$cpus" --observer "$observer")
args+=(--base "$(git -C "$scratch/before" rev-parse HEAD)" --before "$scratch/before/bazel-bin")
args+=(--tip "$(git -C "$scratch/after" rev-parse HEAD)" --after "$scratch/after/bazel-bin")
for block in aa1 aa2; do
    python3 -BS "$driver" "$block" "$out" "${args[@]}"
done
python3 -BS analyze.py noise "$out" "${flags[@]}"
for block in ab1 ab2; do
    python3 -BS "$driver" "$block" "$out" "${args[@]}"
done
python3 -BS analyze.py all "$out" "${flags[@]}"
python3 -IBS table.py "$out/all.json" > "$out/cells.tsv"
```

Inspect the new tables independently. Keep changed revisions, host settings and interrupted runs identifiable. The measurement thresholds have no role in CI.
