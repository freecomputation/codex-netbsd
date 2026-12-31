#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Build only the CLI from a source tree produced by tools/prepare.py.
set -eu
umask 022

root=$(CDPATH= cd "$(dirname "$0")/.." && pwd)
cd "$root"
export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
work=$root/work
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != --update ]; }; then
    echo 'Usage: sh tools/build.sh [--update]' >&2
    exit 2
fi
if [ ! -f "$work/upstream.toml" ]; then
    echo 'Prepare the sources first with python3.13 tools/prepare.py work' >&2
    exit 1
fi
sh tools/check-host.sh
if [ "${1:-}" = --update ]; then
    python3.13 tools/prepare.py --update work
fi
cmp upstream.toml "$work/upstream.toml"
cmp patches/tokio-netbsd.patch "$work/tokio-netbsd.patch"
if ! cmp -s patches/netbsd.patch "$work/netbsd.patch"; then
    echo 'The CLI patch changed. Run sh tools/build.sh --update' >&2
    exit 1
fi
case ${JOBS:-2} in
    ''|0*|*[!0-9]*) echo 'JOBS must be a positive integer.' >&2; exit 2 ;;
esac

# Avoid loading configuration or credentials from the user's Cargo home.
export CARGO_HOME="$work/cargo-home"
export CARGO_TARGET_DIR="$work/target"
export CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
export CC=/usr/pkg/bin/clang CXX=/usr/pkg/bin/clang++
export LIBCLANG_PATH=/usr/pkg/lib PROTOC=/usr/pkg/bin/protoc
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_OPT_LEVEL=1
export CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_PROFILE_RELEASE_STRIP=symbols
export TMPDIR="$work/tmp"
mkdir -p "$CARGO_HOME" "$TMPDIR"
# Respect the hard limit. Rust code generation can exceed the default soft limit.
ulimit -S -d "$(ulimit -H -d)"
ulimit -a
df -h "$work"

cd "$work/upstream/codex-rs"
cargo build --frozen --release -p codex-cli --bin codex -j "${JOBS:-2}" \
    --message-format=json-render-diagnostics > "$work/artifacts.jsonl"
test -x "$CARGO_TARGET_DIR/release/codex"
"$CARGO_TARGET_DIR/release/codex" --version
