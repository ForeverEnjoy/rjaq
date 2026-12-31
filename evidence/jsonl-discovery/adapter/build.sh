#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${RATTLE_BIN:?set RATTLE_BIN to the absolute path of the pinned Rattle executable}"
: "${RATTLE_LIBRARY:?set RATTLE_LIBRARY to the absolute path of the built Rattle library}"
src=$(realpath "$1")
shift
if [ "$#" -eq 0 ]; then set -- plain count; fi
deps=()
for dep in core os access global alloc heap std; do
    deps+=("$dep=$RATTLE_LIBRARY/$dep/$dep.rti")
done
for flavor in "$@"; do
    python3 prepare.py "$src" "$flavor"
    (
        cd "work/$flavor"
        "$RATTLE_BIN" build --unproved -O3 --threads 2 --crate-name rjaq \
            --output "../../$flavor" "${deps[@]}" rjaq=src/main.rt,core,std
    )
    sha256sum "$RATTLE_BIN" "$flavor.patch" "$flavor"
done
