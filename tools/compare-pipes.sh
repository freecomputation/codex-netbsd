#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Compare the stock and patched library against an already exited child.
set -eu
export PATH=/usr/pkg/bin:/usr/pkg/sbin:/bin:/sbin:/usr/bin:/usr/sbin
[ "$(id -u)" != 0 ] && [ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || exit 1
root=$PWD
export CARGO_HOME="$root/work/cargo-home" CARGO_NET_OFFLINE=true
export CARGO_TARGET_DIR="$root/work/probe-target"
export GIT_CEILING_DIRECTORIES="$root/work"
ulimit -c 0
testdir=$root/work/check
mkdir "$testdir"
cp tests/child_pipes.rs "$testdir/main.rs"
cp -R work/crates/tokio-1.52.3 "$testdir/stock"
(cd "$testdir/stock" && git apply --reverse "$root/patches/tokio-netbsd.patch")
cd work/upstream/codex-rs

test_library() {
    cat > "$testdir/Cargo.toml" <<EOF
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
    cargo run --offline --manifest-path "$testdir/Cargo.toml"
}

if test_library stock > "$testdir/control.log" 2>&1; then
    echo "Unmodified Tokio passed on this host"
    cat "$testdir/control.log"
else
    cat "$testdir/control.log"
    grep -F 'register stdout after child exit' "$testdir/control.log"
    grep -F 'Bad file descriptor' "$testdir/control.log"
    echo "Reproduced EBADF with the original library"
fi
test_library ../crates/tokio-1.52.3
echo "Checking repeated registration of terminated child pipes"
i=0
while [ "$i" -lt 30 ]; do
    "$CARGO_TARGET_DIR/debug/check" >/dev/null
    i=$((i + 1))
done
echo "PASS  $i delayed pipe registrations and live input tests"
