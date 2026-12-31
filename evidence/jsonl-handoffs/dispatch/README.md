# JSONL dispatch costs for #712

English | [简体中文](README.zh-CN.md)

This is an offline evaluation of the internal #307 replay at `5a6030652929b97d27223337f1c63b91ac1adf25`. The public CLI always retains its original options. The existing grouping reduced total work in these measurements and delayed the first result slightly. No change to dispatch, discovery, worker selection or public defaults is proposed here.

## What runs

The first phase measures the released CLI, the verified source CLI, the unchanged test adapter with `run 0` and its original adjacent batches of up to 64 records at 1, 2, 4 and 8 requested workers. The zero-worker request calls the serial executor. A request for one worker still launches a thread, transfers owned input and waits for replies.

The second phase compares `run` and `one` in a single theorem-linked executable. The only added case in the replay entry point sets `request.batch = 1`. The default remains 64. Both settings call the same coordinator, query planner, workers and ordered commit path. There is no extra queue or batching layer. The independent `count` build records events and capacities. Its lock and side output are excluded from timing.

The four workloads each have 32768 records in a regular file. `field` selects `.n`. `sparse` uses `select(.ok) | .n` on the same input and emits every 32nd row starting at the first. `skew` puts 393216 padding bytes in the first row. `outlier` puts 524288 padding bytes in row 16385. That record exceeds the input window. The worker prefix ends at 16384 and the rest runs serially. Throughput covers the entire file.

## Reproduce

Run `python3 -IBS verify.py` in this directory to regenerate the fixtures in a temporary directory, check the recorded identities and counters, and recompute all summaries without network access or executables. With the pinned Git object available, `--repo` also regenerates both source exports and checks each file and patch. These checks establish consistency of the archived records. They cannot authenticate omitted executables or replace the original proofs.

Use a Linux x86-64 checkout of the recorded commit, its pinned Rattle toolchain, GNU time, Git, tar and Python with `os.pidfd_open`. Set the paths and choose eight distinct physical cores available on your host. Start in a fresh copy of this evidence directory with a separate output directory. Verify the published Linux x86-64 executable against the release and formula. The script checks its SHA-256. Rebuilding the programs requires the existing verified library, interfaces and checked logic from the repository build.

```sh
repo=/absolute/path/to/rjaq
stable=/absolute/path/to/released/linux-x86_64/rjaq
timer=/absolute/path/to/gnu/time
cpus=16,18,20,22,24,26,28,30
out="$PWD/replay"
(cd "$repo" && bazel build //:rjaq //tests:jsonl_worker_adapter)
execroot=$(cd "$repo" && bazel info execution_root)
python3 -IBS build.py "$repo" "$execroot" paired --out "$out/bin"
python3 -IBS build.py "$repo" "$execroot" count --out "$out/bin"
python3 -IBS cases.py "$out/data"
python3 -IBS checks.py --stable "$stable" --current "$repo/bazel-bin/rjaq" \
  --stock "$repo/bazel-bin/tests/jsonl_worker_adapter" --paired "$out/bin/paired" \
  --count "$out/bin/count" --data "$out/data" --out "$out/results"
taskset -c "$cpus" python3 -IBS bench.py --repo "$repo" --timer "$timer" --stable "$stable" \
  --current "$repo/bazel-bin/rjaq" --stock "$repo/bazel-bin/tests/jsonl_worker_adapter" \
  --paired "$out/bin/paired" --data "$out/data" --out "$out/results"
python3 -IBS verify.py "$out/results" --proofs "$out/bin" --repo "$repo" --write-table
python3 -IBS verify.py
```

The proof steps read the real `--tests` crate and the checked-in `tests/jsonl_worker_adapter.rt`. Each build exports fresh sources with `git archive`, checks the contracts, proves the adapter and the linked test crate with both AnTT inputs, then runs `verdict`. The build records include tool and dependency hashes and every command. `$EXECROOT` denotes the execution root. The verdict checks the program's Rattle obligations. The measurement interpretation also depends on the independent checks below.

## Timing and counters

The observer in `scripts/jsonl_first_result.py` times launch through observed process exit. First result means the parent received a complete LF-terminated valid JSON value on the stdout pipe. Buffering and launch costs are included. The script validates status, full output size, SHA-256, final terminator and empty stderr for every sample. GNU time measures post-exec peak RSS and block I/O. Linux `wait4` accounts for the wrapper and its child. Effective cores equal user plus system CPU time divided by wall time.

The run uses one warmup and five recorded repetitions per cell, shuffling with seed 712. In the second phase each pair uses adjacent invocations and the order varies across measured rounds. `results/samples.jsonl` retains all observations including warmups. `results/timing.json` contains the host, input and executable identities and medians. `results/summary.tsv` combines medians with the corresponding separate counter observation. Each median is computed on that metric's own samples. A dash means that the counter was not measured in that executable.

`results/probes.json` retains the original probe fields and the extra counts. `sends` increments after a mailbox handoff. `scheduled`, `evaluated`, `committed` and `emitted` distinguish rows transferred, attempted, committed and written by the worker path. `active` counts threads that evaluated at least one row. The original `peak_reply` is the largest received batch by output capacity. The count probe also tracks the combined outstanding capacity.

* `span_peak` covers the contiguous bytes from the committed end to the newest validated end, including any leading separator. `pending_payload_peak` counts only the values. `gap_peak` tracks their difference at each observation. `held_peak` includes read-ahead. The entire `window_cap` is counted once.
* `copies_peak` counts the capacities of the separate owned row copies. `replies_peak` tracks capacities of accepted result buffers until the coordinator releases them. `queue_cap` records storage for range descriptors. Batch and result vector tables use their actual capacities multiplied by the native element sizes.
* `retained_peak` is the largest sum at a single recorded ownership transition. Its components are `window_cap` and the five `at_peak_*` fields. Independent maxima cannot be summed. `cancelled_*` records charges abandoned during shutdown before the normal release hook. All workers are joined. These observations cover pipeline buffers and their vector tables. They exclude allocator overhead, mailbox structs, stacks, query state, parser temporaries and the serial tail. The count probe changes scheduling. Its peaks describe that run and should be distinguished from process RSS.

## Boundary and error checks

`results/controls.json` includes direct range-queue checks and end-to-end controls. For `[0,7)`, `[8,15)` and `[16,23)`, the first pair occupies 14 value bytes in a 15-byte span. The two copied row vectors have 16 bytes of capacity in total. A 14-byte window commits the first row, then resumes serially at byte 7. A 6-byte window dispatches nothing. Independent count limits, output budgets and an oversized selected value are also checked.

The existing delay hook holds the first mailbox until the second reply is ready. With batches of 3 and 64 the first batch fails at row 2 or 33 respectively. A later batch succeeds or fails on a different scalar. The serial prefix, first uncommitted interval, diagnostic, both streams and exit status must agree with the serial controls. Evaluation diagnostics identify the offending value without a line field. A separate malformed input checks line 2 and byte 17.

## Observations

On 2026-12-31, all 16 comparisons on this shared AMD EPYC 7K83 host favored the existing batch size of 64 for total wall time and CPU time. Dividing the single-row median by the grouped median gives 3.21 to 11.56 for wall time and 4.98 to 13.87 for CPU time. The grouped setting also delivered the first complete result 0.012 to 0.609 ms later and used 4 to 188 KiB more peak RSS in the medians. The data support retaining the existing grouping for these workloads. They do not establish the best batch size for other workloads.

The first table shows median wall time in ms for the original controls. The verified public source CLI took 4.05% to 5.70% longer than the released CLI in these four runs of the workload matrix. Sparse output also favored the internal serial path over every worker count. The source and release builds differ beyond this experiment.

| Case | Release | Source CLI | Serial | 1 | 2 | 4 | 8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| field | 42.128 | 44.090 | 43.933 | 61.652 | 31.479 | 31.456 | 31.736 |
| sparse | 19.574 | 20.689 | 19.463 | 49.047 | 25.669 | 23.114 | 23.985 |
| skew | 42.034 | 43.734 | 44.514 | 61.428 | 32.513 | 31.893 | 32.005 |
| outlier | 41.684 | 43.792 | 43.578 | 52.702 | 38.254 | 38.975 | 39.352 |

The second table reports paired medians in the order **64 / 1** for each worker request. Throughput counts input rows per second. The final column shows the separate probe's peak retained pipeline capacity in bytes. The default setting in the paired binary took 0.29% to 18.82% longer than the unchanged adapter in the earlier phase. Separate builds and phases can differ, so the dispatch ratios above use only the two settings in the same paired binary.

| Case | Workers | Wall ms | First ms | CPU ms | RSS KiB | Rows/s | Retained bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| field | 1 | 69.347 / 801.945 | 2.152 / 1.896 | 72.594 / 990.370 | 3172 / 3128 | 472523 / 40861 | 534571 / 524833 |
| field | 2 | 33.812 / 390.150 | 2.214 / 2.080 | 60.005 / 712.867 | 3188 / 3136 | 969126 / 83988 | 544290 / 525218 |
| field | 4 | 32.650 / 218.462 | 2.095 / 1.881 | 61.480 / 531.192 | 3216 / 3136 | 1003609 / 149994 | 556961 / 525626 |
| field | 8 | 34.051 / 199.646 | 2.928 / 2.496 | 65.932 / 524.660 | 3252 / 3152 | 962328 / 164130 | 584155 / 526678 |
| sparse | 1 | 58.278 / 665.704 | 2.330 / 1.991 | 61.510 / 853.085 | 3236 / 3184 | 562266 / 49223 | 533921 / 524832 |
| sparse | 2 | 30.194 / 317.985 | 2.055 / 2.039 | 54.039 / 622.682 | 3256 / 3252 | 1085239 / 103049 | 543372 / 525194 |
| sparse | 4 | 24.243 / 156.524 | 2.271 / 1.973 | 52.110 / 457.982 | 3280 / 3192 | 1351638 / 209348 | 553781 / 525604 |
| sparse | 8 | 25.393 / 156.399 | 2.620 / 2.310 | 53.989 / 460.317 | 3264 / 3196 | 1290420 / 209516 | 576147 / 526632 |
| skew | 1 | 69.477 / 800.495 | 2.639 / 2.532 | 72.774 / 986.924 | 3956 / 3900 | 471636 / 40935 | 927087 / 917999 |
| skew | 2 | 34.794 / 379.465 | 2.564 / 2.471 | 62.759 / 697.052 | 4036 / 3908 | 941764 / 86353 | 937188 / 918202 |
| skew | 4 | 33.019 / 207.334 | 2.611 / 2.560 | 63.748 / 519.412 | 3992 / 3908 | 992408 / 158044 | 953363 / 918608 |
| skew | 8 | 34.122 / 201.661 | 2.934 / 2.859 | 65.254 / 519.310 | 4096 / 3980 | 960320 / 162490 | 967602 / 919580 |
| outlier | 1 | 56.746 / 425.580 | 2.107 / 2.096 | 58.468 / 517.828 | 3516 / 3464 | 577453 / 76996 | 534571 / 524833 |
| outlier | 2 | 40.513 / 209.597 | 2.076 / 1.961 | 54.701 / 368.555 | 3660 / 3472 | 808827 / 156338 | 544127 / 525218 |
| outlier | 4 | 41.052 / 131.646 | 2.387 / 2.013 | 55.652 / 285.659 | 3556 / 3476 | 798201 / 248910 | 556951 / 525626 |
| outlier | 8 | 39.466 / 128.246 | 2.690 / 2.081 | 57.039 / 284.055 | 3580 / 3492 | 830274 / 255509 | 583683 / 526752 |

The 64-row setting reduced handoffs from 32768 to 512 on each complete scan and from 16384 to 256 on the worker prefix of `outlier`. In the eight-worker `field` probe the peak contiguous span was 39264 bytes, including 512 separator bytes. The input window had a capacity of 524288 bytes throughout. The observed combined peak for the tracked buffers and metadata was 584155 bytes. For the 64-row competing-error control, the second batch failed first on scalar 8. Only rows 1 through 32 reached stdout. The final commit ended at offset 278 and the first rejected interval was `[279,280)`, containing scalar 4.
