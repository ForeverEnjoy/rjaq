#!/bin/bash
# RATTLE and RATTLE_LIB point to the same compiler and standard libraries as the host build.
# Builds unverified replay/negative controls only. Supply a source checkout and a fresh scratch path.
set -euo pipefail
ulimit -c 0
src=$(realpath "$1")
out=$(realpath -m "$2")
mode=$3
probe=$(dirname "$(realpath "$0")")
rt=$(realpath "$RATTLE")
lib=$(realpath "$RATTLE_LIB")
mkdir -p "$out"
cd "$out"
test ! -e src
cp -R "$src/src" .
cp "$src/tests/jsonl_worker_adapter.rt" .
python3 "$probe/probe_source.py" "$mode" src
opts=(--interface "$lib/core/core.rti" --interface "$lib/std/std.rti" --codegen-interface "$lib/core/core.rtc" --codegen-interface "$lib/std/std.rtc")
objects=()
for dep in core os access global alloc heap std; do objects+=("$lib/$dep/$dep.rtb"); done
"$rt" bodies --tests --threads 2 --crate-name rjaq --output native.rtb "${opts[@]}" src/main.rt
"$rt" interface --tests --crate-name rjaq --output native.rti --codegen-output native.rtc "${opts[@]}" src/main.rt
"$rt" export --crate-name rjaq --output native.rtg native.rtb
name=jsonl_worker
entry=jsonl_worker_adapter.rt
if [[ "$mode" == "stale" ]]; then
    name=rjaq_test_harness
    entry="$RATTLE_HOME/rattle/bazel/harness/plain.rt"
    "$rt" test-list --tests --crate-name rjaq --output native.test-list "${opts[@]}" src/main.rt
    "$rt" bodies --threads 2 --crate-name rjaq --output cli.rtb "${opts[@]}" src/main.rt
    "$rt" object --threads 2 --crate-name rjaq -O3 --whole-program --output cli.rts "${objects[@]}" cli.rtb
    "$rt" link --unproved --table-space 201326592 --crate-name rjaq --output cli cli.rts
    sha256sum cli
fi
"$rt" bodies --crate-name "$name" --output replay.rtb --interface native.rti --codegen-interface native.rtc "${opts[@]}" "$entry"
"$rt" object --crate-name "$name" --threads 2 -O3 --whole-program --output replay.rts replay.rtb "${objects[@]}" native.rtb
"$rt" link --unproved --table-space 201326592 --crate-name "$name" --output replay replay.rts
sha256sum replay
