# What the JSONL workers read and where serial execution resumed

English · [简体中文](method.zh-CN.md)

On 2026-12-31 we tested the [worker path proposal](https://github.com/Constantine3/rjaq/issues/871) on Linux x86-64. The two development CLIs agreed on every checked output, diagnostic and exit status. At four workers the candidate retained two object members per row on the two nested path inputs. **Both readers handed off at the same positions**, including on some valid inputs. These controls explain what changed. The [paired study](https://github.com/Constantine3/rjaq/issues/870) separately decides whether to change the reader.

## Source and scope

[commits](commits) lists the baseline commit, its tree, the candidate commit and its tree in order. The headers of [probes.jsonl](probes.jsonl) and [stream.jsonl](stream.jsonl) identify the CLIs and test executables by SHA-256. Each unmodified CLI matched its own `.verdict` byte for byte. Both used the evaluator from [#865](https://github.com/Constantine3/rjaq/pull/865) and the 192 MiB CLI table reservation from [#866](https://github.com/Constantine3/rjaq/pull/866). The trial baseline predates the [final merge of #866](https://github.com/Constantine3/rjaq/commit/0d7d06eb0a364dbdf86526e3bd5e9264428acf69). A comparison with that merge found differences in 24 files covering contributor instructions, templates, manuscripts, documentation checks and their tests. The interpreter, build inputs, proofs, worker adapter, CLI regression file and sampler sources matched. Recheck affected evidence if those inputs change.

The candidate uses `Keep::path` on a single bounded slice after record discovery. It still validates discarded fields, retains the enclosing row and selected subtree, and applies `eval::fixed_path`. A wrong-type ancestor must survive for evaluation. The `selected` contract on `Query::projection` checks that exactly nonempty `Query::Path` queries return the original keys. It leaves parser equivalence and the end-to-end result outside that proof. Identity, selection, repetition, spills, unsupported expressions, discovery and the serial reader retain their previous behavior.

## Inputs and dispatch

[fixtures.py](fixtures.py) emits compact UTF-8 JSONL with one LF per row and computes each scalar answer as `(37 * i) % 4093` from the zero-based row number `i`. [fixtures.json](fixtures.json) records byte lengths and hashes. For `-c .usage.total_tokens`, `events` contains the 40,000 rows from #870. In `wide` each of 8,192 rows replaces `message` with 32 objects containing `tag`, `ok` and a 20-byte `name`. Its input SHA-256 is `962bdb2309c6931bdef23a74900a9141281942e3c092fee3eec2d133e7d26387`. The two other 8,192-row variants substitute a 384 KiB string every 1,024 rows starting at zero (`skew`), or a 512 KiB string at index 4,096 (`oversize`). The `-c .` controls replay `events` as `whole` and use 16,384 lines of `{"n":i}` as `short`.

[worker_probe.py](worker_probe.py) writes each case as one regular file named `events.jsonl`. For the ten cases below it runs each CLI with default settings and `--threads` 1, 2, 4 and 8. It compares complete stdout, stderr and status with the baseline serial call, checking the expected bytes independently. The 100 Linux `strace` logs gave 0, 0, 2, 4 and 8 successful `CLONE_THREAD` starts respectively, totaling 280 starts and 380 exits including the main tasks. Launch counts alone cannot establish how much work a thread did.

[probe_build.sh](probe_build.sh) uses [probe_source.py](probe_source.py) to modify disposable source copies. It links separate unverified `--tests` adapters at `-O3 --whole-program` with the same table reservation. Each `probe` forces 1, 2, 4 or 8 workers and uses batches of up to 64 records. **The public one-thread command stays serial.** Each run checks starts and joins, active workers, occupied slots, the maximum reply charge, emitted bytes and the reason and offset for resuming serial execution. An extra `late` run per build holds the first single-record batch on `skew` until a later slot replies. Both runs committed all 8,192 rows in order with four active workers.

## Handoffs and materialization

Each entry gives the number of committed records and the byte offset immediately after the last committed value, before its LF. A dash means all rows committed on workers. The same table applies to both builds.

| Case | Reason | 1 forced | 2 | 4 | 8 |
| --- | --- | ---: | ---: | ---: | ---: |
| `events`, `short`, `stale` | none | — | — | — | — |
| `wide` | window | — | — | — | 303 / 523248 |
| `skew` | window | — | — | — | 373 / 524117 |
| `oversize` | window | 4096 / 1448960 | 4096 / 1448960 | 4096 / 1448960 | 4096 / 1448960 |
| `whole` | budget | 46 / 16073 | 23 / 8015 | 11 / 3815 | 5 / 1730 |
| `bad` | window | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |
| `wrong` | evaluation | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |
| `budget` | budget | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |

Per build 22 of 40 ordinary adapter runs handed off, with 10 window, 8 budget and 4 evaluation cases. Restricting to 2, 4 or 8 gives 17 of 30, or 8 of 18 on the six large inputs alone. These are observed adapter counts. No fallback frequency is inferred for timed runs.

The first 8 × 64 records can fill the 512 KiB input window, including separators, even when every row fits. The separate 512 KiB waiting budget is divided among workers. A compact object reserves `32 * slice_bytes + 16` before printing. Thus `whole` stops early. The four-worker run evaluated 35 rows before and 26 after, while the eight-worker run evaluated 31 and 43. Speculative work varies with scheduling. In both cases the committed prefix was identical, so comparing totals for `whole` would be misleading.

The four-worker counts below cover evaluated slices only. `oversize` covers just its parallel prefix.

| Case | Rows | Member writes before → after | Plain-span bytes before → after |
| --- | ---: | ---: | ---: |
| `wide` | 8192 | 843776 → 16384 | 7962624 → 0 |
| `events` | 40000 | 280000 → 80000 | 12228890 → 0 |
| `skew` | 8192 | 57344 → 16384 | 5641093 → 0 |
| `oversize` | 4096 | 28672 → 8192 | 1248170 → 0 |
| `short` | 16384 | 16384 → 16384 | 16384 → 16384 |

Only fixed input slices increment these counters. `member_writes` counts retained object member insertions or replacements including ancestors. `span_bytes` counts plain spans copied by the string decoder. `large_bytes` restricts this to spans of at least 65,536 bytes and fell from 3,145,728 to zero on `skew`. Framing copies, cloned query keys, escape expansion, allocation and output formatting are outside the counters. Zero plain-span bytes can still involve copying and allocation.

## Errors and the negative control

Line numbers start at 1 and byte offsets within these lines start at 0. For `.a.n` the final four cases put one test row after 256 valid outputs and before a final 17. In `stale`, `{"a":{"n":1},"\u0061":{"k":2}}` yields `null`. In `bad` a trailing comma inside a discarded array stops discovery. Serial execution reports line 257, byte 20. In `wrong` a later ancestor is `[1,2]` and indexing it fails. Both errors preserve only the first 256 results and exit 5. In `budget` the selected 98,304-byte string exceeds even a single worker's encoding allowance. Serial execution prints it and the final 17 exactly once.

The native and CLI regressions also cover missing and null ancestors, escaped and byte keys, retained containers and XJON values. [stale_probe.py](stale_probe.py) runs a compiled mutation that skips replacing an existing key when a later ancestor projects to an empty object. On a separate three-record input the candidate always emitted `3\nnull\n17\n`. The mutant emitted `3\n1\n17\n` with 2, 4 and 8 workers while default and 1 stayed correct. The targeted native regression trapped with `SIGILL`. The independent eligibility test still passed with harness code 50. The CLI regression passed on the candidate and failed on the mutant. [stale.json](stale.json) retains both sets of outputs and the executable digests.

## Pipes and failing sinks

[stream_probe.py](stream_probe.py) adds 280 public calls per build across the same five requests, plain diagnostics and `--json-errors`. [stream.jsonl](stream.jsonl) also contains two separate test-adapter observations per build. The 15-second watchdog checks for hangs. The [first-line measurement](https://github.com/Constantine3/rjaq/issues/709) runs separately. Small reads and pipe backpressure do not force a particular kernel write size.

- 100 stdin calls keep the writer open between fragments, with default buffering and `--unbuffered`. The consumer reads one byte at a time. A split UTF-8 character, unfinished discarded tail and split escaped duplicate key produce `"雪"\nnull\n17\n` at the expected boundaries. `open_writer` gives each chunk length and cumulative bytes consumed before the next write. All 60 failing calls exited before EOF with just `3\n` and status 5.
- 100 file calls repeat the five small controls unchanged and padded with trailing spaces to 65,536 bytes. The two syntax errors report line 2 at byte 27 or 20. Wrong-type errors remain evaluation failures.
- 80 sink checks use 8,192 rows of 48 bytes, a variant with an extra 512 KiB in row 4,097, and a malformed suffix. With stdout stalled at 4,096 bytes the observed task counts were 1, 1, 3, 5 and 9. Read 3 then 5 bytes to complete the first line. Draining the malformed case preserves all 8,192 lines before the error at line 8,193, byte 35. Closing after one line or before launch gives 141 and empty stderr. `close` hashes only the eight bytes consumed. Writing the bad-suffix case to `/dev/full` reports an I/O error and status 2 first.
- These stream inputs differ from the main fixtures. Four-worker adapters committed 8,192 / 393215 on the regular input and resumed serially at 4,096 / 196607 on the oversized input. Each delivered 65,536 bytes.

## Published tools

The [peer survey](https://github.com/Constantine3/rjaq/issues/296) used released rjaq as its independent reference. [Release and documentation checks](peers/latest.json) matched the archive for 35 programs and six exclusions, including the rjaq checksum list pinned by the installation formula. [Two further exclusions](peers/inspection.json) require interactive selection. Only the transient signed query of a checksum redirect was removed. [evidence.json](peers/evidence.json) records the original manifest digest and the public digest. The [sample rows](peers/samples.jsonl) are unchanged.

[Commands](peers/commands.py) distinguish seven identical argument sets, three explicit variants and 28 native equivalents. For four of the latter (`sq`, `dasel`, `ndjson-cli` and `jsonfilter`) the file feeds stdin by redirection. The explicit qj and sjq thread settings are requests. Peer dispatch was not instrumented. The [survey](peers/survey.py) used four distinct physical cores, a 120-second watchdog and a 4 GiB RSS limit. Resource observations are diagnostic only.

[Results](peers/comparison.tsv) show file/pipe for each command, with [decisions](peers/decisions.tsv) and [counts](peers/counts.json). Among 608 valid-input cases 394 matched (`M`), 154 changed bytes (`B`), 56 exited 1 (`X1`) and four added stderr (`W`). Among 152 malformed cases only released rjaq reproduced its exact reference in all four cells (`E`). There were 64 failures with the expected prefix and a diagnostic (`P`), 50 other failures (`D`) and 34 successes on malformed input (`S`).

- jq, jaq, gojq and qj returned 3 for the duplicate leaf and `null` for the duplicate ancestor. Both malformed cases preserved `3\n` and status 5 with a different diagnostic. Explicit four-thread qj agreed. gojq reordered fields on whole objects.
- sjq returned the earlier value 1 in both duplicate cases and accepted both malformed rows, printing `3\n2\n17\n` or `3\n1\n17\n`, even with four threads requested. `--no-od` restored the error prefix while retaining the duplicate-key difference. zq preserved the file prefix but also printed 17 after the bad row on pipes.
- DuckDB SQL rejected both duplicate examples and accepted both malformed rows. Polars returned 1 for both duplicates and lost the valid prefix on parse failure. Both matched the six large valid cases.

## Completeness and replay

[verify.py](peers/verify.py) reconstructs the order using seed 871 for 38 profiles × two input modes × ten cases. It recomputes eligibility from the complete stream digests and lengths, status, stderr, pipe delivery, completion and resource limits. All 760 initial observations remain. All 324 matching large valid cases repeated once and matched again. The four small controls ran once. The verifier accounts for all 1,084 rows including details for all 366 initial nonmatches against a successful-output check. Indices into `jobs` and `streams` are zero-based. Only previews are clipped.

The paired archive has a separate completeness check. For each block reconstruct both randomized arms for 30 cells, including the initial round in each phase. Require exactly `30 × 2 × (101 + 16) = 7020` observations, correct stream lengths and hashes, no trailing bytes, and no missing or extra rows. Expanding shared fields must recover the original file digest. Retain both initial rounds and exclude only those predefined warm-ups from summaries.

Use absolute paths in the shell variables. Set `p` to this directory, `repo` to the checkout containing the archived sampler and `scratch` to a new directory. Verify the peer tables offline with Python 3.11 or newer.

```sh
set -eu
scratch=$(mktemp -d)
(cd "$p" && sha256sum --quiet -c results.sha256 && sha256sum --quiet -c stream.sha256)
(cd "$p/peers" && sha256sum --quiet -c SHA256SUMS)
python3 -IBS "$p/peers/verify.py" "$repo" "$p/fixtures.py" "$p/peers" \
    > "$scratch/table.tsv" 2> "$scratch/counts.json"
cmp "$p/peers/comparison.tsv" "$scratch/table.tsv"
cmp "$p/peers/counts.json" "$scratch/counts.json"
```

For the Linux controls set `before_src` and `after_src` to separate source checkouts and `before` and `after` to the matching verified CLI files. Compare the digests with the probe headers. Export `RATTLE` for the pinned compiler, `RATTLE_LIB` for its core and std interfaces and seven library objects, and `RATTLE_HOME` for the tree containing `rattle/bazel/harness/plain.rt`. Use `strace` with thread tracing allowed, procfs, 4 KiB pages, unlimited address-space and data limits and at least eight available logical CPUs. Substitute available CPU sets for the recorded ones.

```sh
cmp "$before" "$before.verdict"
cmp "$after" "$after.verdict"
sha256sum "$before" "$after"
python3 -IBS "$p/fixtures.py" "$scratch/data" > "$scratch/fixtures.json"
cmp "$p/fixtures.json" "$scratch/fixtures.json"
bash "$p/probe_build.sh" "$before_src" "$scratch/base-count" count
bash "$p/probe_build.sh" "$after_src" "$scratch/new-count" count
bash "$p/probe_build.sh" "$after_src" "$scratch/mutant" stale
taskset -c 20-29 python3 -IBS "$p/worker_probe.py" "$scratch/data" "$before" "$after" \
    "$scratch/base-count/replay" "$scratch/new-count/replay" \
    --traces "$scratch/traces" > "$scratch/probes.jsonl"
taskset -c 20-29 python3 -B "$p/stale_probe.py" "$after_src" "$scratch/mutant" "$after" \
    > "$scratch/stale.json"
(cd "$scratch" && taskset -c 0-11 python3 -IBS "$p/stream_probe.py" "$before" "$after" \
    "$scratch/base-count/replay" "$scratch/new-count/replay" > "$scratch/stream.jsonl")
```

For a fresh survey, follow `docs/benchmarks/jsonl-threads/peers/README.md` for the pinned tools, Python runtime, loaders, isolation and private `paths` file. [Refreshing](peers/refresh.py) contacts upstream services. Inspect any drift before running the pinned offline survey. The survey uses the archived manifest. Record a changed inventory separately.

```sh
inventory="$repo/docs/benchmarks/jsonl-threads/peers/programs.json"
python3 -IBS "$p/peers/refresh.py" "$scratch/metadata" "$inventory" > "$scratch/refresh.json"
taskset -c 20,22,24,26 python3 -IBS "$p/peers/survey.py" "$paths" "$repo" \
    "$p/fixtures.py" "$scratch/replay"
```
