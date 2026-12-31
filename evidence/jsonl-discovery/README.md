# JSONL range discovery on four regular files

[简体中文](README.zh-CN.md) · [Issue #711](https://github.com/Constantine3/rjaq/issues/711) · [Reproduction](REPLAY.md) · [Counters](adapter/README.md) · [CLI survey](peers/comparison.md)

On 2026-12-31, I measured the existing [range reader at 7b2ac61](../../src/json/ranges.rt) using separate single-threaded drivers. This branch holds evidence for an issue comment. It leaves the interpreter, public options and worker scheduler unchanged.

**Discovery constructed no retained JSON trees, string payloads or keys on these inputs.** The reader still validated all bytes, decoded transient scalars, maintained a bounded input window and returned placeholders. The measurements support keeping the existing discard path. They do not establish zero allocations or an absence of CPU cost.

I repeated the [original measurements](https://github.com/ForeverEnjoy/rjaq/tree/02755d6bdda80b9399eb481fd6a8502e0f038cd6/evidence/jsonl-discovery) after the worker path landed. Only the driver entry point needed adaptation for the new CLI callback. The range reader, counters and workloads stayed the same. The two sets of construction counts and range traces agree.

## Measured costs

Each pair gives median elapsed milliseconds and median peak RSS in KiB across three runs. All four files were regular files. Each run used logical CPU 46 on a shared Linux host, opened the same input for that case, and wrote stdout to a regular file. Measurements include process startup, opening and parsing, and the side report for the three driver columns. [Raw samples](timing.json) include input progress, invocation order, warm-ups, block I/O and both stream digests.

The [pooled summary](aggregate.json) takes the median of all 15 measured samples per cell, including the slower run. Each complete experiment uses the same shuffled order, 1 warm-up and 5 measurements per cell. See [run A](timing.json), [run B](timing-b.json) and [run C](timing-c.json). Other builds were active during the first run. Host load fell for the next two.

| Workload | Records | Discover | Discover + `.n` | Serial driver `.n` | Released CLI | Main CLI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short rows | 196,608 | 31.052 / 2216 | 259.731 / 2356 | 210.880 / 1832 | 276.015 / 2612 | 265.021 / 2548 |
| Discard 128 KiB per row | 32 | 3.952 / 2216 | 4.861 / 2396 | 3.848 / 1848 | 4.364 / 2612 | 4.509 / 2612 |
| Skip nested values | 1,024 | 23.079 / 2216 | 39.061 / 2416 | 21.219 / 1840 | 41.446 / 2612 | 43.024 / 2552 |
| Select 128 KiB per row | 32 | 3.902 / 2196 | 8.237 / 2752 | 7.332 / 2588 | 8.604 / 3372 | 8.275 / 3312 |

Discovery calls `JsonRanges::next` with a 524,288-byte window. The discovery-only mode commits each boundary without evaluating or emitting a result. The evaluating mode takes a borrowed slice, parses it again with the path plan, runs `Program::apply`, writes the result, then commits. The serial driver uses the same expression and printer through `Stream::read_path` directly. No timed row fell back. The public CLI columns use `-c .n FILE` as end-to-end controls.

Including discovery and the second parse took **23.2%, 26.3%, 84.1% and 12.3% longer** than the serial driver in table order. Peak RSS also rose in each case. The main CLI took 3.3% longer on discarded strings and 3.8% longer on nested inputs. It took 4.0% less time on short rows and 3.8% less time on selected strings. The direction varied across runs. For example, main took 365.448 ms on short rows in the first run and 264.212 ms in the third. These observations include host noise. The extra parse, validation, window handling and output costs cannot be isolated by subtraction. These runs do not measure worker throughput.

## What was constructed

The separate counting driver observes completed objects, arrays, maps, keys and values with owned text, byte or numeric payloads. Bytes sum the lengths of the payloads and keys. This excludes transient inline scalars, container storage, buffer capacity, evaluator clones and allocator overhead. A temporary control changed just the discovery keep mode to `Keep::All`. Its counts match an independent decode and its byte offsets match the original. That artificial control was excluded from timing.

| Workload | Discovery values / bytes | Transient Int / Bool / literal null | Control values / bytes | Evaluation payload bytes incl. keys |
| --- | ---: | ---: | ---: | ---: |
| Short rows | 0 / 0 | 393215 / 0 / 0 | 589824 / 393216 | 196608 |
| Discard string | 0 / 0 | 32 / 0 / 0 | 128 / 4194464 | 32 |
| Skip nesting | 0 / 0 | 230400 / 57344 / 57344 | 405504 / 2126848 | 1024 |
| Select string | 0 / 0 | 32 / 0 / 0 | 128 / 4194464 | 4194336 |

All four discovery runs reported zero retained member insertions, array pushes and decoded string buffer bytes. A short-row integer straddled a window and used the slower skipped-number path. The selected large field contributes 4,194,304 bytes only at evaluation, plus 32 one-byte keys. [Construction counts and proofs](adapter/identities.json) and [positive control](adapter/calibration.json) include the full accounting.

## Controls and limits

- Both [release](adapter/checks-verdict.json) and [main](checks-main.json) references passed 162 driver checks each. These include exact TSV boundary traces, multiline and adjacent values, split escapes, tiny reads, oversized input, empty windows, the last committed offset, and an evaluation error preceding a malformed tail.
- With `-c --json-errors .n`, the three-row example emitted only `1\n`, then `invalid_input` at line 2, byte 17, status 5. [72 additional public CLI comparisons](controls.json) cover files and pipes with `.n`, `.`, `.n | type` and `[.n]`. Both public executables agreed on status and both output streams.
- The [independent CLI survey](peers/comparison.md) tested 34 released programs, including qj, sjq, zq and analytical readers. Of 136 combinations, 100 qualified and matched in every timed run. These comprised 28 with identical arguments, 60 native file commands and 12 native commands with redirected input. [Excluded results](peers/probes.jsonl) include 28 output mismatches, 3 unexpected diagnostics, 4 exits with status 1 and 1 timeout. It was a separate run with a different order on the same logical CPU. The survey cannot attribute costs to discovery.
- [Build identities](build.json) and [driver records](adapter/identities.json) distinguish the release, main, development executables and theorem-linked verdicts. The development and verdict binaries differ. The driver timings and ordinary counting checks use the verdict outputs. The artificial positive control uses a separate development build. Neither the calibrated counters nor a development executable enter the timing loop.
