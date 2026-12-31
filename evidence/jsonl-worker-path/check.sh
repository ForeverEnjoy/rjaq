#!/usr/bin/env bash
# Rebuild the tables without running any benchmark programs.
set -euo pipefail
repo=$(realpath "$1")
base=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
echo "Writing the reconstructed data in $scratch"
cd "$base"
sha256sum --quiet -c prereg.sha256 repeat.sha256 results.sha256 stream.sha256
(cd peers && sha256sum --quiet -c SHA256SUMS)
(cd serial && sha256sum --quiet -c SHA256SUMS)
python3 -IBS revisions/recreate.py "$repo"
python3 -IBS fixtures.py "$scratch/gen" > "$scratch/fixtures.json"
cmp fixtures.json "$scratch/fixtures.json"
python3 -IBS peers/verify.py "$repo" "$base/fixtures.py" "$base/peers" \
    > "$scratch/comparison.tsv" 2> "$scratch/counts.json"
cmp peers/comparison.tsv "$scratch/comparison.tsv"
cmp peers/counts.json "$scratch/counts.json"
(cd "$scratch" && python3 -IBS "$base/serial/loop_probe.py" "$base/serial" --verify "$base/serial/loops.jsonl" > paths.tsv)
cmp serial/loops.tsv "$scratch/paths.tsv"
python3 -IBS correlate.py "$repo"
export PYTHONPATH="$base"
for phase in original repeat; do
    flags=()
    if [[ "$phase" = repeat ]];then
        flags+=(--repeat)
    fi
    out="$scratch/$phase"
    python3 -BS compact.py expand "$phase/archive" "$out"
    python3 -BS analyze.py noise "$out" "${flags[@]}" > "$out/calibration.log"
    cmp "$phase/noise.json" "$out/noise.json"
    python3 -BS analyze.py all "$out" "${flags[@]}" > "$out/check.log"
    cmp "$phase/all.json" "$out/all.json"
    python3 -IBS table.py "$out/all.json" > "$out/cells.tsv"
    cmp "$phase/cells.tsv" "$out/cells.tsv"
done
(cd "$scratch" && ln -s original trials && ln -s "$base/interrupted" interrupted && \
    python3 -BS "$base/partial.py" > confirmed.json)
cmp interrupted/paired-only.json "$scratch/confirmed.json"
echo "Both series, paired estimates, interrupted prefix, serial controls and peer survey were verified."
