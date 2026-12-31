#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sha256sum --check --quiet SHA256SUMS
python3 -IBS evidence-verify.py
python3 -IBS audit-controls.py
python3 -IBS aggregate.py > "$tmp/aggregate.json"
cmp aggregate.json "$tmp/aggregate.json"
python3 -IBS generate.py "$tmp/data" >"$tmp/generation"
cd peers
sha256sum --check --quiet SHA256SUMS
python3 -BS verify.py --data "$tmp/data" > "$tmp/summary.json"
cmp summary.json "$tmp/summary.json"
python3 -BS framing.py "$tmp/data" > "$tmp/framing.json"
cmp framing.json "$tmp/framing.json"
python3 -BS present.py > "$tmp/comparison.md"
cmp comparison.md "$tmp/comparison.md"
python3 -BS present.py --zh > "$tmp/comparison.zh-CN.md"
cmp comparison.zh-CN.md "$tmp/comparison.zh-CN.md"
echo "PASS  peer survey, rejected output streams and both tables"
