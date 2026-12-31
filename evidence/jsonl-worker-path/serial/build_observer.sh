#!/bin/bash
# Build an untimed, unverified observer from a pinned commit without touching a working tree.
set -euo pipefail
ulimit -c 0
repo=$(realpath "$1")
revision=$2
dest=$(realpath -m "$3")
here=$(dirname "$(realpath "$0")")
rt=$(realpath "$RATTLE")
lib=$(realpath "$RATTLE_LIB")
test "$revision" = "$(git -C "$repo" rev-parse "$revision^{commit}")"
mkdir "$dest"
cd "$dest"
export TMPDIR="$dest" PYTHONDONTWRITEBYTECODE=1
git -C "$repo" rev-parse "$revision" "$revision^{tree}" > observer-build
git -C "$repo" archive "$revision" src | tar -xf -
find src -type f | LC_ALL=C sort | xargs sha256sum > original.sha256
python3 -IBS "$here/observe_source.py" src
find src -type f | LC_ALL=C sort | xargs sha256sum > observed.sha256
opts=(--interface "$lib/core/core.rti" --interface "$lib/std/std.rti"
      --codegen-interface "$lib/core/core.rtc" --codegen-interface "$lib/std/std.rtc")
objects=()
for dep in core os access global alloc heap std; do objects+=("$lib/$dep/$dep.rtb"); done
sha256sum "$rt" "$lib/core/core.rti" "$lib/std/std.rti" "$lib/core/core.rtc" "$lib/std/std.rtc" \
    "${objects[@]}" "$here/observe_source.py" "$here/build_observer.sh" | cut -d' ' -f1 > toolchain
"$rt" bodies --threads 2 --crate-name rjaq --output observe.rtb "${opts[@]}" src/main.rt
"$rt" object --threads 2 --crate-name rjaq -O3 --whole-program --output observe.rts "${objects[@]}" observe.rtb
"$rt" link --unproved --table-space 201326592 --crate-name rjaq --output observe observe.rts
sha256sum observe observed.sha256 original.sha256 observer-build toolchain > observer.sha256
cat observer.sha256
