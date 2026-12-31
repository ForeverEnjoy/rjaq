# Reproduce #711 on 7b2ac61

English | [简体中文](README.zh-CN.md)

The adapter measures JSON range discovery and serial `.n` evaluation in independent copies of `7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0`. It leaves the checkout and public CLI alone. There are no worker threads, queues of replies or proposed interpreter changes.

The only driver change since 55aea31 is in `prepare.py`. It pins 7b2ac61 and passes the existing probe to the CLI's new evaluation callback, retaining the evaluation category and common exit handling. The measurement module, counting hooks, fixtures, checks and proof commands are unchanged. The test-only parallel worker remains disabled.

## Build

Use a Linux x86-64 checkout with the repository's pinned Rattle revision `3237c1496bb7566637d2bacf51c67d8c984d4e56`. The commands assume the normal repository setup and a completed proved CLI build. That build supplies Rattle, the library interfaces, proofs and checked logic. Set `repo` to the checkout and choose an empty directory for the fixtures. The included generator writes the input, expected output and exact offset files used in this run. The final serial reference was the 0.19.0 Linux x86-64 release with SHA-256 649d7c5bd804411583295a50d10bdac29aca4d632bfb7d2eb65a86ddd3ded4b5. Run the following from the adapter directory.

```bash
repo=/absolute/path/to/rjaq
released_cli=/absolute/path/to/rjaq-linux-x86_64
fixtures=/absolute/path/to/data
python3 generate.py "$fixtures"
execroot=$(cd "$repo" && bazel info execution_root)
base="$execroot/bazel-out/k8-fastbuild/bin/external/rattle+"
export RATTLE_BIN="$base/rattle"
export RATTLE_LIBRARY="$base/library"
bash build.sh "$repo"
python3 check.py "$fixtures" --reference "$released_cli" --json checks.json
python3 calibrate.py "$fixtures"
python3 verdict.py "$execroot" plain count --threads 4
python3 check.py "$fixtures" --reference "$released_cli" --verdict --json checks-verdict.json
sha256sum plain count plain.verdict count.verdict
```

`build.sh` exports only the pinned `src` and `proofs` directories using `git archive`. `prepare.py` installs the driver and the two reader adapters. `instrument.py` adds the counters to the count copy only. Each generated patch (`plain.patch` or `count.patch`) can also be applied independently to a fresh copy of the base with `git apply`. `build.sh` uses `rattle build --unproved -O3` to generate quick development binaries named `plain` and `count`.

`verdict.py` takes the same source trees and runs the pinned `bodies`, `theorem` and `verdict -O3` steps. It uses the dependency order and options of the binary rules, the logical library paths recorded in `logic.tsv`, and the existing built library theorems. It starts with a fresh temporary directory for each flavor. There is no `--trial`, `--only` or `--unproved` on those steps. The executable files `plain.verdict` and `count.verdict` are the actual verdict outputs. The per-flavor `*-verdict.json` records source digests, commands, exit codes, log hashes and artifact hashes. The field `equal` compares each development binary to the separately compiled verdict. The two compilation routes can produce different byte sequences. Identify the executable actually measured by its own SHA-256. The verdict checks Rattle obligations for the adapted program. Counter definitions and the measurement interpretation require the independent checks below.

## Run

```text
./plain.verdict discover|evaluate|serial FILE WINDOW STATS_JSON|- [TRACE_TSV|-] [READ_WIDTH]
./count.verdict discover|evaluate|serial FILE WINDOW STATS_JSON|- [TRACE_TSV|-] [READ_WIDTH]
```

Use the plain flavor for wall time and peak RSS. Use the count flavor in a separate run. Supply distinct files for input, stats and trace. A dash disables that side output. `WINDOW` is the fixed byte budget of the range reader, set to 524288 for the primary runs. The default read width of zero leaves reads uncapped. A positive width limits each read from the same file descriptor for buffer boundary tests. The optional trace has no header. Each Ready result writes `number<TAB>start<TAB>end<LF>` with one-based record numbers and zero-based half-open byte intervals. Disable tracing for timing.

All modes open one regular file and compile the same compact, structured-error `.n` query. The adapter requires a JSON path plan. Setup, opening the file and any requested side output are included in process-level costs.

* `discover` runs the real `JsonRanges::next` and commits each ready range immediately. The range reader uses `Reader::next(false, Keep::Skip)`. No ready range is reparsed or emitted. `Step::Serial` stops early with status 42 and `fallback=true`. Exclude partial scans from whole-file comparisons.
* `evaluate` looks up the borrowed bytes of each ready range, calls `Reader::next(false, Keep::path(keys, None))` on the complete slice and runs the compiled expression through `Program::apply` with the regular compact printer. It commits only after output succeeds. On `Step::Serial`, the real `into_serial` resumes from the last committed end. `Stream::read_path` chooses the input error and records its location. No invalid range is published.
* `serial` skips discovery and uses `Stream::read_path` from the start, with the same evaluator. An independent CLI run of `-c --json-errors .n FILE` checks the streams and status. Whole slices and a buffered stream may encounter different key or number boundaries.

The adapter uses one pending slot, a single runtime, direct calls to the evaluator and the chosen path plan. It does not benchmark the public CLI's argument processing, arbitrary queries, general pipeline scheduling or multi-worker execution. The discovery-only mode skips evaluation even for a syntactically valid row that would fail `.n`.

## Count definitions

`ready` and `committed` distinguish scanned and committed ranges. `committed_end` is the last safe resume offset. `range_bytes` sums value widths without inter-record separators. `largest` is the largest ready range. `evaluated` counts successful evaluations of ready ranges and `serial_rows` counts successful serial evaluations. `fallback` records `Step::Serial`.

The plain build leaves `discovery`, `evaluation` and `serial` null. The count build keeps three separate reader totals. Each includes successful inner events even if the enclosing row later fails. A second parse after a fallback appears only under `serial`. Counts accumulate over the run, so a later duplicate key can discard an earlier counted value. They are source-level events, independent of whether a compiler elides a temporary or uses a register.

| Fields | Interpretation |
| --- | --- |
| `value_returns`, `skip_returns` | Successful returns of `Reader::value` and the subset called with `Keep::Skip`. Quoted keys use a separate path. XJON keys parsed as complete values appear here. |
| `inline_scalars`, `skip_inline_scalars` | Integer, Boolean, floating-point and literal-null results, separately by skip mode. `fast_ints` counts the actual immediate return after `integer_prefix`. `skip_numbers` counts slower skipped numbers returning a null placeholder. |
| `null_returns`, `literal_nulls` | All null returns, including placeholders, versus only successful JSON `null` tokens. |
| `materialized_values` | Sum of `objects`, `arrays`, `maps`, `text_values` (UTF-8 or raw), `byte_values`, `number_strings` (big integer or decimal) and `key_strings`. Each completed returned container or owned payload counts once. Empty skipped XJON byte wrappers are reported under `skip_byte_wrappers` separately. |
| `materialized_bytes` | Cumulative `value_bytes + key_bytes`. These are the lengths of those text, byte, numeric-spelling and quoted-key payloads. Empty containers contribute zero payload bytes. This excludes vector capacity, container bookkeeping, allocator overhead, the fixed range window, evaluator clones and output buffers. Allocation volume and peak live memory require separate measurements. |
| `quoted_keys`, `key_strings` | Successful quoted key reads and the subset returning a string or raw text. The path reader may clone a matching key or decode a split or escaped key. |
| `skip_strings`, `skip_string_bytes` | Completed decoder skip calls, including quoted keys, and the sum of decoder buffer lengths at return. |
| `skip_objects`, `skip_arrays` | Containers completed with skip mode, even though their return is a placeholder. |
| `field_inserts`, `array_pushes`, `number_prefix_bytes` | Retained object-member insertions, array-item pushes and number-prefix bytes copied at refills on the exercised reader paths. |

## Cross-checks

`check.py` runs 27 file and configuration combinations in three modes on both flavors. It compares exact stdout, stderr and status for evaluating runs, byte-for-byte TSV traces, cursor and fallback fields, and equality of discovery counters across modes that scanned the same input. The four strict JSON corpora are independently decoded from the fixture offsets using Python's JSON decoder. The probe checks nested container, key, scalar and byte counts against those values.

The controls include multiline input, multiple values on one line, widths 1, 2, 3 and 7, split Unicode escapes, empty input, a zero window and an oversized record. The malformed tail emits only `1\n` and reports line 2 byte 17. An earlier evaluation error wins over a later malformed row. A selected composite value exercises the container and payload counters. An XJON byte-string control checks the empty wrapper case.

`calibrate.py` builds a temporary development copy of the counter variant with one extra change, shown by `all-control.patch`. It forces `Keep::All` instead of `Keep::Skip` during discovery. For each of the four regular corpora it checks that offsets are unchanged and that the counts of constructed values, retained members, keys and payload lengths agree with an independent decode. This deliberately altered copy is a counter sensitivity check. It has no role in timing or in the tested production behavior.
