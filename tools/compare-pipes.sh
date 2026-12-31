#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Compare the stock and patched library against an already exited child.
set -eu
export PATH=/usr/pkg/bin:/usr/pkg/sbin:/bin:/sbin:/usr/bin:/usr/sbin
[ "$(id -u)" != 0 ] && [ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || exit 1
root=$(CDPATH= cd "$(dirname "$0")/.." && pwd)
cd "$root"
cmp upstream.toml work/upstream.toml
cmp patches/tokio-netbsd.patch work/tokio-netbsd.patch
version=$(python3.13 -c 'import tomllib; print(tomllib.load(open("upstream.toml", "rb"))["tokio"]["version"])')
testdir=$(mktemp -d "$root/work/pipe-comparison.XXXXXXXX")
trap 'rm -rf "$testdir"' EXIT
export CARGO_HOME="$root/work/cargo-home" CARGO_NET_OFFLINE=true
export CARGO_TARGET_DIR="$testdir/target"
export GIT_CEILING_DIRECTORIES="$root/work"
ulimit -c 0
ulimit -S -d "$(ulimit -H -d)"
mkdir "$testdir/probe"
cp tests/child_pipes.rs "$testdir/probe/main.rs"
cp -R "work/crates/tokio-$version" "$testdir/stock"
(cd "$testdir/stock" && git apply --reverse "$root/patches/tokio-netbsd.patch")
cd work/upstream/codex-rs

test_library() {
    cat > "$testdir/probe/Cargo.toml" <<EOF
[workspace]
[package]
name = "netbsd-pipe-check"
version = "0.0.0"
edition = "2024"

[[bin]]
name = "check"
path = "main.rs"

[dependencies.tokio]
path = "$1"
features = ["rt", "io-util", "process", "time"]
EOF
    cargo build --offline --manifest-path "$testdir/probe/Cargo.toml" || return 1
    "$CARGO_TARGET_DIR/debug/check"
}

if test_library ../stock > "$testdir/control.log" 2>&1; then
    echo "Unmodified Tokio passed on this host"
    cat "$testdir/control.log"
else
    if ! grep -Fq 'register stdout after child exit' "$testdir/control.log" ||
        ! grep -Fq 'Bad file descriptor' "$testdir/control.log"; then
        cat "$testdir/control.log" >&2
        exit 1
    fi
    echo "Reproduced EBADF with the original library"
fi
test_library "../../crates/tokio-$version"
echo "Checking repeated registration of terminated child pipes"
i=0
while [ "$i" -lt 30 ]; do
    "$CARGO_TARGET_DIR/debug/check" >/dev/null
    i=$((i + 1))
done
echo "PASS  $i delayed pipe registrations and live input tests"
