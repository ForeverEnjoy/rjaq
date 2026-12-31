# Handoff cost on short JSON records

[简体中文](README.zh-CN.md) · [Issue #712](https://github.com/Constantine3/rjaq/issues/712) · [Driver and counters](dispatch/README.md) · [External commands](peers/comparison.md)

Keep the existing grouping of up to 64 adjacent records. In all 16 comparisons on 2026-12-31 it finished earlier and used less CPU than a handoff per row. It also delayed the first complete result by 0.012–0.609 ms and raised median peak RSS by 4–188 KiB. These four inputs give no reason to add another batcher. They leave the best size on other inputs open.

## Reading the measurements

The [production snapshot](https://github.com/Constantine3/rjaq/commit/5a6030652929b97d27223337f1c63b91ac1adf25) contains the merged [internal workers](https://github.com/Constantine3/rjaq/pull/811). Each file has 32,768 rows. In the field projection, 512 handoffs carried the same rows as 32,768 single sends. With two workers the medians were 33.812 and 390.150 ms. A large row in the middle of the file cuts the worker prefix to 16,384 rows. The measurements include resuming serial execution at that point.

The [paired experiment](dispatch/results/summary.tsv) compares the two settings within one executable. The [unchanged driver and CLI](dispatch/README.md) provide separate controls. The source CLI took 4.05–5.70% longer than the released CLI across the four files, and the paired binary with the usual grouping took 0.29–18.82% longer than the unchanged driver. Those measurements used different builds and phases. Only the two settings of the paired executable isolate the handoff change.

[Counter runs](dispatch/results/probes.json) record useful work and simultaneous buffer capacity. The [boundary checks](dispatch/results/controls.json) cover byte counts, separate owned copies, output reservations, forced out-of-order replies and competing errors. The public flag and the planning policy belong to [#308](https://github.com/Constantine3/rjaq/issues/308). This evidence branch leaves both untouched.

## Check the data

Run `bash verify.sh` from this directory in a checkout of this branch. With the base Git object available, `python3 -IBS dispatch/verify.py --repo ../..` also reconstructs the two modified source exports. Reproduction steps and caveats are in the [dispatch report](dispatch/README.md) and the [peer method](peers/README.md). The hashes and recorded build identities support consistency checks. Verification of the executables themselves requires the builds.

The external survey uses the same input generator. Its four-case view contains 296 combinations. Of the 290 applicable commands, 215 matched the valid streams. On malformed input 8 matched the entire failure and another 117 retained the correct prefix and signaled failure. The [table](peers/comparison.md) marks those groups separately. It also records 44 commands with different prefix or diagnostic behavior and 46 that returned success. The archive retains the full seven-case run shared with the public CLI study to preserve sample order. The two reports use the same observations.
