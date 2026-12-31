# JSONL projection checks for [rjaq #711](https://github.com/Constantine3/rjaq/issues/711)

[简体中文](README.zh-CN.md) · [Results](comparison.md) · [Program identities](programs.json) · [Raw samples](samples.jsonl)

This companion survey measures the released CLI and other published tools on the same four regular files. It checks end-to-end `.n` output. CLI times cannot identify how many values a range reader constructs. The separate development adapter addresses that question.

## Recompute without downloading any tools

Use Python 3.11 or newer from the directory containing this file. The first command checks the manifest relative to the archive. The generated input and output files stay in a scratch directory.

```sh
sha256sum -c SHA256SUMS
scratch=$(mktemp -d)
python3 -B generate.py "$scratch/data"
python3 -B verify.py --data "$scratch/data" > "$scratch/summary.json"
cmp summary.json "$scratch/summary.json"
python3 -B framing.py "$scratch/data" > "$scratch/framing.json"
cmp framing.json "$scratch/framing.json"
python3 -B present.py > "$scratch/comparison.md"
cmp comparison.md "$scratch/comparison.md"
python3 -B present.py --zh > "$scratch/comparison.zh-CN.md"
cmp comparison.zh-CN.md "$scratch/comparison.zh-CN.md"
```

`generate.py` is shared with the adapter checks. This survey uses only `small`, `discarded`, `nested` and `selected`. The first contains 196,608 short rows. Two others have 32 rows each with a 128 KiB ASCII field either discarded or selected. The nested case has 1,024 rows with arrays of mixed values after the field. The independent oracle parses each row and serializes the selected integer or string with one LF. The runner checks file digests and oracle bytes before and after sampling.

`verify.py` reconstructs the seed-711 order, checks the identities, probes, statuses, limits and all six rounds, then recomputes the numerical summary. `framing.py` regenerates each recorded stdout and stderr from the inputs and the observed output form, including mismatches, partial output before timeouts and errors. It compares byte lengths, SHA-256 and first differing offsets where applicable.

## Measurement and eligibility

- `run.json` records UTC times, hardware, affinity, environment, commands and digests. Every probe ran with CPU affinity restricted to a single logical CPU. All programs used a fresh scratch directory and the same regular file for each case. Input was a file argument or a direct regular-file descriptor on stdin. No producer pipeline or output fixup was used.
- `probes.jsonl` checks all 136 program and file combinations. Exit zero, empty stderr and stdout equal to every expected byte are all required. The formal round order is reshuffled with a dedicated random generator. Round 0 is the warm-up. The five subsequent rounds count only when all six results also pass. No timing for a rejected pair enters the tables.
- `meter.py` starts `time.monotonic_ns()` just before launching prlimit and GNU time and stops after waiting for exit. Stdout and stderr go to separate regular files. Hashing and validation follow the timed operation. GNU time reports maximum RSS in KiB and filesystem input and output counters with `%M %I %O`. The counters include output activity and do not isolate temporary file traffic. A limit of 120 seconds and 4 GiB applies. A 50 ms watchdog observes GNU time's direct child. The exit measurement checks peak RSS too. A stopped process may have no final GNU time report.
- A single field, `paths["time"]`, identifies the timer. `identity.files` verifies its SHA-256 before screening and again after the last measurement. `meter.trial` executes the resolved path from that same field. The pinned digest in `meter.py` is also recorded in `run.json` and `support.json`. No PATH lookup selects the timer.
- A separate observer checked the running GNU time executable through Linux procfs. `timer-screen.json` records a check during screening, before the warm-up. `timer_observer.py` began during the warm-up, sampled wrappers during the rounds and rechecked the argument and resolved file when the runner ended. `timer-observed.json` records the same-file and digest checks. These are independent spot checks. The sampler verifies its own timer even without the observer.
- The 136 exploratory runs in `pilot.jsonl` used `pilot-profiles.json` and `pilot-meter.py`. The kernel lacks task/children, so that exploratory watchdog could only check RSS when GNU time returned. The formal meter adds a process-group lookup. A separate interrupted qualification run received SIGTERM after 32 completed checks. Those records remain in `interrupted.jsonl`. The incomplete command has no completed observation. The formal screen restarted from the first pair. Neither preliminary file contributes to reported medians.

## Tool inventory and replay

The survey was refreshed on 2026-12-31. `programs.json` records the release, exact tag and revision, observed version, artifact and documentation digests, and loader dependencies where applicable. The release checks follow each project's latest stable release link or npm's latest package metadata. `support.json` adds archive members, runtime identities and Git blob IDs checked against upstream docs. It includes the separate release README for jello. The rjaq digest was compared with the published asset and the formula. Missing ELF build IDs are left null. Script entry points are identified with their script hashes and runtime metadata. `package.json` and `package-lock.json` record the two npm commands and their transitive dependencies.

To take new measurements on Linux, prepare local copies of the recorded binaries and dependencies. Fill a private copy of `paths.example.json` with absolute paths, including the resolved GNU time executable. Point the formula at the checked release formula, and supply loader libraries matching the recorded digests. Polars uses the files from the two pinned wheels. jonq uses its recorded Python launcher beside the jq binary in bin/ with its wheel contents under the sibling site/ directory. For the two Node commands, prepare the locked dependencies with npm ci and lifecycle scripts disabled. The sampler itself does not download tools. It blocks socket creation and outbound connections with libseccomp.

```sh
python3 -B run.py "$private_paths" "$scratch/data" "$scratch/results" "$cpu"
```

The destination must be new or empty. The original public data and summaries remain unchanged. Startup-library and interpreter checks intentionally identify the tested runtime. A different runtime requires separate evidence.
