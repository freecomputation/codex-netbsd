#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Verify an existing build host without installing or changing packages.
set -eu

export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
fail() { echo "$*" >&2; exit 1; }
[ "$(id -u)" != 0 ] || fail "Run this check and the build as a regular user."
[ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || fail "Expected NetBSD 11.1 on amd64."
for tool in git rustc cargo clang clang++ cmake gmake pkg-config bindgen protoc \
    python3.13 perl bash rg readelf; do
    command -v "$tool" >/dev/null || fail "Missing tool: $tool"
done
test -r /usr/pkg/lib/libclang.so || fail "Missing /usr/pkg/lib/libclang.so"
uname -srm
compiler=$(rustc -vV)
printf '%s\n' "$compiler"
cargo --version
protoc --version
python3.13 -V
printf '%s\n' "$compiler" | grep -x 'host: x86_64-unknown-netbsd' >/dev/null || fail "Expected the native NetBSD Rust compiler."
rustc --version | awk -F '[ .]' '$2 == 1 && ($3 > 99 || ($3 == 99 && $4 >= 1)) {ok=1} END {exit !ok}' ||
    fail "Rust 1.99.1 or newer is required for this build."
tmp=$(mktemp -d "${TMPDIR:-/var/tmp}/codex-probe.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
cat > probe.rs <<'RS'
fn main() {
    assert!(cfg!(all(target_os = "netbsd", target_arch = "x86_64")));
    println!("Native Rust executable passed.");
}
RS
rustc --edition 2024 -o probe probe.rs
./probe
printf '#include <sys/types.h>\n#include <net/if.h>\n' > probe.h
LIBCLANG_PATH=/usr/pkg/lib bindgen probe.h --allowlist-type ifreq -o bindings.rs
grep -q 'struct ifreq' bindings.rs || fail "Failed to generate NetBSD interface bindings."
