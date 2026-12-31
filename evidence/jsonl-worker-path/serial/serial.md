# Which JSONL calls entered the serial record loop?

English · [简体中文](serial.zh-CN.md)

This 2026-12-31 check covers the independent [worker path repeat](https://github.com/Constantine3/rjaq/issues/871#issuecomment-8261764327) after [#867](https://github.com/Constantine3/rjaq/pull/867). The earlier study keeps its own executable identities and observations. Both new arms share the same `serial_records` source, worker coordination and CLI table reservation. Only the candidate projects nonempty object paths in worker slices.

## How to read the controls

The header of [loops.jsonl](loops.jsonl) records source revisions, trees, toolchain and executable SHA-256 digests. For every query we compared the actual verified CLI with a separate observer compiled from the same source. The verified CLI matched its own `.verdict`. The observer linked with `--unproved` and the same 192 MiB table setting. Neither tracing nor observer code ran during timing.

[observe_source.py](observe_source.py) modifies a disposable archive of `src/`. The observer still calls `parallel::execute` with its real thread and file limits. It counts entries into `serial_records`, attempts to read, visits on successful reads, completed visits, EOFs, read failures and visit failures. It also records `Program::execute_stream` and the actual strategy, `JsonRanges::into_serial`, worker stop calls and pool statistics after joining. Observer messages on stderr are consumed separately before the remaining diagnostics are compared byte for byte. On the verified CLI, `strace` independently counts successful thread launches and exits. It cannot see internal Rattle calls.

The `loop.events` array reports the order of the pool summary, stream conversion, stream execution and final counters. `pool.scheduled - pool.committed` counts records assigned to workers without a corresponding commit by the coordinator. At handoff this must equal `resume.pending`, the actual number of pending ranges. This includes work already evaluated and work that never ran. `pool.evaluated - pool.committed` counts only evaluated rows without a worker commit and can depend on scheduling. Normal completion also stops workers. A stop alone does not imply discarded work.

## Six measured inputs

Each numeric cell under a thread request counts calls to the visit callback inside `serial_records` in **one untimed execution**. A positive count means one invocation of that loop. A dash means the loop was never entered. All entries apply to each build. The [complete table](loops.tsv) separates calls, attempts to read and visits, including cases where the loop runs but never sees a valid row.

| Input | Default | 1 | 2 | 4 | 8 | How the serial phase starts |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `wide` | 8192 | 8192 | — | — | 7889 | At 8 workers the window fills after 303 commits |
| `events` | 40000 | 40000 | — | — | — | Only default and 1 |
| `whole` | 40000 | 40000 | 39977 | 39989 | 39995 | Reply budget reached after 23, 11 or 5 commits |
| `short` | 16384 | 16384 | — | — | — | Only default and 1 |
| `skew` | 8192 | 8192 | — | — | 7819 | At 8 workers the window fills after 373 commits |
| `oversize` | 8192 | 8192 | 4096 | 4096 | 4096 | Window handoff at record 4097 |

For each build the 30 calls comprised 12 serial starts, 8 handoffs to this loop and 10 full worker completions. The 20 loop entries made 389,897 read attempts, visited and completed 389,877 records and observed EOF 20 times. The coordinator committed 214,923 worker results. Together they accounted for all 604,800 input records. In particular, at **four workers**, `wide` and `events` never entered the extracted loop. `whole` and `oversize` entered it for the suffix. The serial stage used `path` for fixed paths and `records` for identity.

Of the 215,780 records scheduled for workers, 857 were still pending at handoff. All came from `whole`. At 2, 4 and 8 workers the respective pending counts were 105, 245 and 507. Of these 857 records, 74 had been evaluated on the baseline and 77 on the candidate. This difference in speculative work did not change the committed prefix. The input-window handoffs had no pending ranges. All 84 workers started per build were stopped and joined. The buffered serial stream resumed at the byte just after the last committed value, before its LF. At handoff the extracted loop started only after all workers had joined.

## Other ways to leave the pool

Nine additional inputs use the same five requests. With the standard inputs, this gives 75 calls per executable. Each public CLI invocation has a corresponding observer run. The two public CLIs and observers agreed on output bytes, diagnostics and status for every matching command. Each CLI had 55 successes, 10 exits with status 5 and 10 with status 141. Each verified CLI started 182 threads and recorded 257 exits including the 75 main tasks. Across these 75 calls per arm we recorded 54 loop entries and 23 stream conversions. The loop routes and committed prefixes agreed on both arms. Activity and speculative evaluation counts may vary with scheduling.

- `tiny` and `stdin` delivered the same three rows through a small regular file and a pipe. Both used the loop directly for all requests. `stale` exercised a duplicate escaped ancestor. With workers it committed all 258 records without a handoff.
- After 256 ordered commits, `bad` handed back a malformed record. The loop failed its first read with zero visits. In `wrong` the first read succeeded but the visit failed on the wrong-type ancestor. Neither case reached the later good row. Both exited 5. In `budget` the selected string exceeded the reply budget and the loop completed the last two visits.
- A handoff does not imply entry into `serial_records`. The `direct` control uses `select(.ok) | .n` and a 98,304-byte selected string. At 2, 4 and 8 workers it reached the reply budget after 256 commits. `Program::execute_stream` used `Plan::Direct` for two rows, with zero entries into the extracted loop.
- With 2, 4 or 8 workers, `closed` starts with the read end of stdout already closed. The first ordered write failed and no stream conversion followed. In `closed_tail` the first record exceeded the reply budget and returned four pending ranges to the serial stream. The loop failed at the first visit. Both returned 141 without diagnostics. There was no reader to receive output in either case.

## Recheck the evidence

Use a writable scratch directory. Set `s` to the absolute path of this directory, which includes the original [fixtures.py](fixtures.py) and [worker_probe.py](worker_probe.py). [loop_probe.py](loop_probe.py) regenerates the inputs, checks the source digests of the probe scripts, reconstructs the requested arguments and expected record boundaries, and rejects missing, extra or inconsistent rows. The offline check requires no CLI or network.

```sh
set -eu
scratch=$(mktemp -d)
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
(cd "$scratch" && python3 -IBS "$s/loop_probe.py" "$s" --verify "$s/loops.jsonl" > paths.tsv)
cmp "$s/loops.tsv" "$scratch/paths.tsv"
```

For a live replay, start with the merged #866 commit in a disposable clone. The reconstruction script checks the recorded tree IDs and supplies local commit IDs for the two sources. Supply the verified CLI paths in `before` and `after` with their matching `.verdict` files. Use the matching Linux x86-64 Rattle compiler and library directory in `RATTLE` and `RATTLE_LIB`. [build_observer.sh](build_observer.sh) exports each commit under a new scratch path, builds one observer at a time and leaves both checkouts unchanged. Use Python 3.11 or newer, `strace`, unlimited process address and data limits, and at least eight available logical CPUs. Adapt the recorded CPU set to the host. Match both CLI digests to the archived header before comparing results. The observer runs the public command line, including the real CPU-count check. It uses no test adapter. The 30-second timeout guards against a hang.

```sh
python3 -IBS "$s/../revisions/recreate.py" "$repo" --local-ids > "$scratch/ids"
set -- $(awk '$1 ~ /^repeat-/ {print $3}' "$scratch/ids")
sha256sum "$before" "$after"
bash "$s/build_observer.sh" "$repo" "$1" "$scratch/base"
bash "$s/build_observer.sh" "$repo" "$2" "$scratch/candidate"
(cd "$scratch" && taskset -c 16-25 python3 -IBS "$s/loop_probe.py" "$s" \
    --observer "$scratch/base" "$scratch/candidate" --cli "$before" "$after" > replay.jsonl)
(cd "$scratch" && python3 -IBS "$s/loop_probe.py" "$s" --verify replay.jsonl > replay.tsv)
```
