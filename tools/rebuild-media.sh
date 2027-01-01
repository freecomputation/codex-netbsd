#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Requires the existing pinned prepare.py workspace. No installation or upload.
set -eu
cd "$(dirname "$0")/.."
root=$(pwd -P)
case "$root" in *[!A-Za-z0-9_./+-]*) echo 'Use a simple checkout path.' >&2; exit 2;; esac
[ "$#" = 0 ] && [ "$(id -u)" != 0 ] || exit 2
export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
export SOURCE_DATE_EPOCH=1796083200 TZ=UTC LC_ALL=C
export RUSTFLAGS="--remap-path-prefix=$root=/usr/src/codex-netbsd"
export CFLAGS="-ffile-prefix-map=$root=/usr/src/codex-netbsd"
export CXXFLAGS="$CFLAGS"
unset CARGO_ENCODED_RUSTFLAGS RUSTC_WRAPPER RUSTC_WORKSPACE_WRAPPER
python3.13 -IBS tools/stage_deps.py
sh tools/build.sh
exec python3.13 tools/media.py
