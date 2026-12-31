#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum --check --quiet SHA256SUMS
cmp dispatch/cases.py peers/cases.py
(cd dispatch && sha256sum --check --quiet SHA256SUMS && python3 -IBS verify.py)
(cd peers && sha256sum --check --quiet SHA256SUMS && python3 -IBS verify.py)
cmp peers/comparison.md <(python3 -IBS peers/present.py --subset 712)
cmp peers/comparison.zh-CN.md <(python3 -IBS peers/present.py --subset 712 --zh)
echo "Verified handoffs and both four-case peer tables"
