# Projecting .n from four regular files

English | [简体中文](comparison.zh-CN.md)

2026-12-31. 34 released programs, 136 tool and file combinations. 100 passed screening and 100 matched in the warm-up and all five rounds.

Each cell gives median wall time in milliseconds / median peak RSS in MiB over five runs. The same logical CPU ran each command, including launch and output. These are end-to-end CLI observations on valid JSONL. They cannot isolate range discovery, value construction or error handling. Command families are shown separately.

Tool links point to upstream documentation. See [program identities](programs.json) for the releases and exact versions.

## Identical arguments, `-c .n FILE`

| Tool | Small rows | Discarded string | Skipped nesting | Selected string | Decision and scope |
| --- | ---: | ---: | ---: | ---: | --- |
| [rjaq](https://raw.githubusercontent.com/Constantine3/rjaq/6b93175074145b2d890e7037ca9c07d5dcbbdc05/README.md) | 272.898 / 2.55 | 4.589 / 2.55 | 40.024 / 2.55 | 8.931 / 3.29 | Verify the release asset against the formula. Use this as a CLI control for all four files. |
| [jq](https://raw.githubusercontent.com/jqlang/jq/34f7186b86743a083a589741b6cea95293524108/README.md) | 226.072 / 2.68 | 36.598 / 2.67 | 91.487 / 2.68 | 108.102 / 2.69 | Check one scalar per input in source order. Keep exact stream checks. |
| [jaq](https://raw.githubusercontent.com/01mf02/jaq/aba8cad2067e7e854a6fc4f1879bb728150e1a0a/README.md) | 336.947 / 10.44 | 7.222 / 15.91 | 55.427 / 13.97 | 13.410 / 15.92 | Run the release with the pinned loader and the same filter. Keep integer and string cases. |
| [gojq](https://raw.githubusercontent.com/itchyny/gojq/d12562d5df5ce08fad7b6389861dd3fd9d50d5db/README.md) | 834.490 / 11.20 | 16.411 / 9.73 | 246.712 / 11.24 | 26.891 / 10.39 | Check the independent evaluator with the same arguments. Require both large-field cases. |
| [qj](https://raw.githubusercontent.com/6/qj/67569d66af8cb337b6c33e65060cd0a55385eac2/README.md) | 71.642 / 9.03 | 5.736 / 12.65 | 10.448 / 12.03 | 8.089 / 12.68 | Verify loader dependencies and the full scalar stream. Keep the same file interface. |
| [sjq](https://raw.githubusercontent.com/simdjson/sjq/107f89c40a0b0439dc61b02fdbe211bd62bdc204/README.md) | 24.206 / 13.75 | 3.912 / 5.22 | 9.223 / 11.42 | 6.928 / 7.55 | Check SIMD projection on ordered rows. Measure valid inputs independently of malformed-tail semantics. |
| [zq](https://raw.githubusercontent.com/Enriquefft/zq/979276c6618148ecebce071527d2daf63f1af2f3/README.md) | 105.712 / 2.96 | 4.155 / 2.17 | 25.416 / 2.15 | 21.894 / 3.56 | Require byte equality on all four files. Limit the conclusion to this query. |

## Native commands with a file argument

| Tool | Small rows | Discarded string | Skipped nesting | Selected string | Decision and scope |
| --- | ---: | ---: | ---: | ---: | --- |
| [qq](https://raw.githubusercontent.com/JFryy/qq/76cb81f8ab5f38f5dd956082369a5abe416d53d5/README.md) | 787.135 / 262.45 | exit 1 | 282.144 / 106.53 | exit 1 | Unpack the JSONL array. The scanner rejected both files containing 128 KiB fields. |
| [tq](https://raw.githubusercontent.com/commandzero/tq/214b39945989edcfc3b693b21c27bf6c5fd1f366/README.md) | timeout | 267.941 / 19.86 | 8479.961 / 13.27 | 273.315 / 19.93 | Decode as JSONL. Exclude the short-row timeout and retain the three exact outputs. |
| [fq](https://raw.githubusercontent.com/wader/fq/6f01e5ba28957801ba6154458c0e89d1eb7e8941/README.md) | 31150.377 / 244.65 | 102.651 / 43.02 | 556.164 / 154.49 | 106.477 / 46.32 | Use the JSONL decoder and iterate its array. This avoids the pilot timeout on short rows. |
| [yq](https://raw.githubusercontent.com/mikefarah/yq/c445872bc57a912fb752f753abb620fd249f8f09/README.md) | 2853.450 / 24.80 | 26.138 / 16.93 | 600.969 / 17.44 | 29.013 / 18.49 | Request compact JSON from the JSON reader. Check document separators explicitly. |
| [fx](https://raw.githubusercontent.com/antonmedv/fx/0cd57fae925d65f2f488b227d9c141316859e893/README.md) | 2741.452 / 30.93 | 40.266 / 29.41 | 340.918 / 30.40 | 175.043 / 30.57 | Use the strict JavaScript reducer with JSON serialization to preserve quotes on strings. |
| [jello](https://raw.githubusercontent.com/kellyjonbrazil/jello/8af3970366723eb40408ad823edbf2b893e9617e/README.md) | 1615.077 / 22.30 | 62.983 / 23.06 | 214.815 / 22.46 | 89.290 / 23.12 | Stream a Python projection over input records. Verify final newlines for both scalar types. |
| [mlr](https://raw.githubusercontent.com/johnkerl/miller/be73dcd88b96976f06c21e2a2cd9c0f74b653bd5/README.md) | 720.743 / 115.37 | 59.799 / 33.19 | 667.909 / 198.91 | 65.236 / 45.89 | Print JSON-encoded fields in the JSONL reader. This preserves quoted strings. |
| [polars](https://raw.githubusercontent.com/pola-rs/polars/08b2814ce6386c0efe0fea512912353f42a8b7b6/README.md) | 294.382 / 64.06 | 215.059 / 63.86 | 235.085 / 62.85 | 209.389 / 74.76 | Project one column. Headerless CSV quoting matches these integers and letters. It has different escaping rules for other strings. |
| [duckdb](https://raw.githubusercontent.com/duckdb/duckdb/8d78114e90a53823803660bf821f6073ac87da8c/README.md) | 104.771 / 57.17 | 78.752 / 52.11 | 101.908 / 71.75 | 83.649 / 61.35 | Use a single SQL thread and to_json on the selected column. Check row order. |
| [qsv](https://raw.githubusercontent.com/dathere/qsv/00998d00c5793f3cc394c6d06f2ee77624e457a1/README.md) | different bytes | different bytes | different bytes | different bytes | The SQL projection included a CSV header. Keep the original output and exclude all four. |
| [dsq](https://raw.githubusercontent.com/multiprocessio/dsq/0ff1a1218f57fbd81d9dae48e82cbe3f24572b88/README.md) | different bytes | different bytes | different bytes | different bytes | The native SQL query returned an array of objects. Exclude the wrapped results. |
| [trdsql](https://raw.githubusercontent.com/noborus/trdsql/d02cd91adc553408935605f09217b5ade48f766d/README.md) | 429.581 / 18.97 | 43.173 / 22.20 | 201.828 / 24.17 | different bytes | Raw SQL output preserved integers and stripped string quotes. Time the integer cases only. |
| [logq](https://raw.githubusercontent.com/MnO2/logq/c11d15aca9a2c0be70d1106453fc8ded44cc72b1/README.md) | 23.878 / 5.96 | 5.116 / 5.96 | 9.813 / 5.70 | different bytes | Use one scan thread. CSV omitted JSON quotes on strings. Keep the integer cases. |
| [jsift](https://raw.githubusercontent.com/aikoschurmann/jsift/e931e21c138b8f6a3597f0dea8c41530d797be09/README.md) | 35.561 / 4.52 | 9.365 / 5.07 | 12.898 / 5.07 | different bytes | TSV selected the requested column. Its unquoted string output excludes the large selected field. |
| [super](https://raw.githubusercontent.com/superdb/super/b57661b49662d9ccc352f0d2940d082e905451ed/README.md) | 152.525 / 44.16 | 32.791 / 49.15 | 40.349 / 53.93 | 59.349 / 63.27 | Emit each selected value as JSON and check the full output order. |
| [jg](https://raw.githubusercontent.com/micahkepe/jsongrep/28d55ce89546178b281951aac2cb249762cafc92/README.md) | 130.888 / 1.83 | 7.182 / 1.95 | 70.352 / 1.88 | 12.624 / 2.09 | Use the machine-readable JSONL path selection without label or color bytes. |
| [jdx](https://raw.githubusercontent.com/eladbash/jdx/ebe4c3c880c578069e15245acac5920288fbd5dc/README.md) | different bytes | different bytes | different bytes | different bytes | The noninteractive NDJSON query emitted input objects without the last LF. Exclude all four. |
| [jql](https://raw.githubusercontent.com/yamafaktory/jql/3caa45eda5284864d4639317ccea3273874f03c2/README.md) | 128.479 / 57.20 | 6.401 / 18.00 | 18.006 / 31.23 | 16.655 / 41.23 | Use the line reader and inline JSON selector. Limit its scope to one value per line. |
| [jp](https://raw.githubusercontent.com/jmespath/jp/1331b6f3cbdbea8820b89eea5b8d1a92148f6b32/README.md) | different bytes | different bytes | different bytes | different bytes | Direct file projection produced one null on each input. Exclude this single-document path. |
| [jj](https://raw.githubusercontent.com/tidwall/jj/edc12d8082f6012a0b3577f3421f18eb42b51a12/README.md) | different bytes | different bytes | different bytes | different bytes | The stream selector produced one array. Keep its framing visible and exclude all four. |
| [nu](https://raw.githubusercontent.com/nushell/nushell/9d9b5bd62f818f160df11c0e6cea6482fb7459d0/README.md) | 1640.256 / 30.36 | 20.097 / 30.04 | 78.093 / 30.16 | 30.808 / 30.36 | Read strict JSON objects and print one serialized value per row. Joining alone omitted the final LF. |
| [jonq](https://github.com/duriantaco/jonq/blob/78f3ff06c48b456d573f589558d34771fd9137f0/README.md#L134-L156) | exit 1 | 334.703 / 53.17 | 712.473 / 100.24 | exit 1 | Use raw projection for scalar output. Keep the two exact cases and retain the two chunk-limit errors. |
| [flatjsonl](https://github.com/vearutop/flatjsonl/blob/af23716c5a658284a90333fb240582717eaacb01/README.md#L333-L336) | stderr output | stderr output | stderr output | different bytes | The raw-key reader logged progress even at verbosity zero and omitted string quotes. Require empty stderr. |

## Native commands with regular-file stdin

| Tool | Small rows | Discarded string | Skipped nesting | Selected string | Decision and scope |
| --- | ---: | ---: | ---: | ---: | --- |
| [sq](https://raw.githubusercontent.com/neilotoole/sq/33b617f03b86a56ca62fa4171702ea2ac2a13cc0/README.md) | 3218.159 / 132.68 | 778.988 / 108.28 | 1148.704 / 100.25 | 926.078 / 112.89 | Use json_quote in a single text column. Native CSV had lost quotes around the selected strings. |
| [dasel](https://raw.githubusercontent.com/TomWright/dasel/10a84d04b959afe5121bdbc172b3e50369370ac7/README.md) | different bytes | different bytes | different bytes | different bytes | Compact JSON still contained extra blank lines. Exclude the four nonmatching streams. |
| [ndjson-map](https://github.com/mbostock/ndjson-cli/blob/dcff1be298070fc4df88776442ca200768a4b970/README.md) | 766.683 / 68.34 | 99.676 / 53.14 | 168.079 / 50.95 | 109.289 / 57.49 | Use the published NDJSON map command with d.n on regular-file stdin. Retain this additional streaming control. |
| [jsonfilter](https://github.com/jsonlines/jsonfilter/blob/7180dfb6695cb4df7677a807c2fd79724154ce70/readme.md) | 591.754 / 50.99 | 214.854 / 82.73 | 216.100 / 50.45 | 290.018 / 83.55 | Use the published key selector and check each scalar including the final LF. Keep this additional stream parser. |

## Excluded from every case

- [jqp](https://github.com/noahgorstein/jqp/blob/79214e6ec436ded2eef3eb6cccc36cc0ad54ae0e/README.md#L48-L66) · [release](https://github.com/noahgorstein/jqp/releases/tag/v0.9.0) · Interactive jq editor
- [jless](https://github.com/PaulJuliusMartinez/jless/blob/21dd6100edb47145bb9570931bec29697bcd0d9b/README.md#L3-L22) · [release](https://github.com/PaulJuliusMartinez/jless/releases/tag/v0.9.0) · Interactive document pager
- [gron](https://github.com/tomnomnom/gron/blob/badf401da553eb41b7ffde4be6a64809ed0ed846/main.go#L53-L67) · [release](https://github.com/tomnomnom/gron/releases/tag/v0.7.1) · Emits path assignments and needs a separate selection and reconstruction step
- [jsonl-cli](https://github.com/Raknaos/jsonl-cli) · [release](https://github.com/Raknaos/jsonl-cli/releases) · No published release in GitHub Releases. Source checkout excluded from stable cohort.

## Pilot and revised commands

The pilot matched 92 of 136 combinations. The formal screen ran all combinations again. fq switched from per-line fromjson to the JSONL decoder after a short-row timeout. Nushell switched from joining lines to printing each row to preserve the final newline. sq used a text column with json_quote to preserve quotes. jonq originally wrapped selected values in objects. Raw projection passed the discarded and nested cases. Small and selected still hit its chunk limit.
