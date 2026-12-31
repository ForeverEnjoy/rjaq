# JSONL range discovery on four regular files

[简体中文](README.zh-CN.md) · [Issue #711](https://github.com/Constantine3/rjaq/issues/711) · [Reproduction](REPLAY.md) · [Counters](adapter/README.md) · [CLI survey](peers/comparison.md)

On 2026-12-31, I measured the existing [range reader at 55aea31](../../src/json/ranges.rt) using separate single-threaded drivers. This branch holds evidence for an issue comment. It leaves the interpreter, public options and worker scheduler unchanged.

**Discovery constructed no retained JSON trees, string payloads or keys on these inputs.** The reader still validated all bytes, decoded transient scalars, maintained a bounded input window and returned placeholders. The measurements support keeping the existing discard path. They do not establish zero allocations or an absence of CPU cost.

## Measured costs

Each pair gives median elapsed milliseconds and median peak RSS in KiB over five measured runs with one preceding warm-up. All four files were regular files. Each run used logical CPU 2 on a shared Linux host, opened the same input for that case, and wrote stdout to a regular file. Measurements include process startup, opening and parsing, and the side report for the three driver columns. [Raw samples](timing.json) include input progress, invocation order, warm-ups, block I/O and both stream digests.

| Workload | Records | Discover | Discover + `.n` | Serial driver `.n` | Released CLI | Main CLI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short rows | 196,608 | 30.163 / 2488 | 256.290 / 2744 | 209.336 / 2236 | 257.333 / 2612 | 261.847 / 2604 |
| Discard 128 KiB per row | 32 | 3.466 / 2536 | 4.678 / 2672 | 3.625 / 2232 | 4.290 / 2608 | 4.321 / 2616 |
| Skip nested values | 1,024 | 22.208 / 2528 | 39.472 / 2748 | 21.518 / 2204 | 39.687 / 2612 | 39.304 / 2616 |
| Select 128 KiB per row | 32 | 3.736 / 2496 | 7.641 / 3148 | 7.040 / 3000 | 8.446 / 3368 | 8.305 / 3376 |

Discovery calls `JsonRanges::next` with a 524,288-byte window. The discovery-only mode commits each boundary without evaluating or emitting a result. The evaluating mode takes a borrowed slice, parses it again with the path plan, runs `Program::apply`, writes the result, then commits. The serial driver uses the same expression and printer through `Stream::read_path` directly. No timed row fell back. The public CLI columns use `-c .n FILE` as end-to-end controls.

Including discovery and the second parse took **22%, 29%, 83% and 9% longer** than the serial driver in table order. Peak RSS also rose in each case. The two CLI builds were within 2% of each other by median elapsed time, with main slower on short rows and discarded strings. These observations include host noise. The extra parse, validation, window handling and output costs cannot be isolated by subtraction. These runs do not measure worker throughput.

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
- The [independent CLI survey](peers/comparison.md) tested 34 released programs, including qj, sjq, zq and analytical readers. Of 136 combinations, 100 qualified and matched in every timed run. These comprised 28 with identical arguments, 60 native file commands and 12 native commands with redirected input. [Excluded results](peers/probes.jsonl) include 28 output mismatches, 3 unexpected diagnostics, 4 exits with status 1 and 1 timeout. Its samples used a separate CPU and run order. The survey cannot attribute costs to discovery.
- [Build identities](build.json) and [driver records](adapter/identities.json) distinguish the release, main, development executables and theorem-linked verdicts. The development and verdict binaries differ. The driver timings and ordinary counting checks use the verdict outputs. The artificial positive control uses a separate development build. Neither the calibrated counters nor a development executable enter the timing loop.
