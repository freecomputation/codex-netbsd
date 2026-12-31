#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Install only the package built in this disposable guest and remove it after testing.
set -eu

export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
[ "$#" = 1 ] && [ "$1" = --disposable-guest ] && [ "$(id -u)" = 0 ] &&
    [ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || exit 2
[ ! -e /usr/pkg/bin/codex ] && [ ! -L /usr/pkg/bin/codex ] || exit 1
dir=/home/builder/port
mkdir "$dir"
cp -R tools tests patches upstream.toml bundle "$dir/"
chown -R builder "$dir"

su - builder -c 'set -eu
    cd port
    (cd bundle && cksum -a SHA256 -c SHA256)
    set -- bundle/codex-*-netbsd-11.1-amd64.tar.gz
    [ "$#" = 1 ] && [ -f "$1" ] || exit 1
    tar -xzf "$1"
    /usr/pkg/bin/python3.13 tools/netbsd_package.py codex-*-netbsd-11.1-amd64 out
'
set -- "$dir"/out/codex-netbsd-*.tgz
[ "$#" = 1 ] && [ -f "$1" ] || exit 1
pkg=$1
name=$(basename "$pkg" .tgz)
(cd "$dir/out" && cksum -a SHA256 -c SHA256)
pkg_add -I "$pkg"
[ "$(pkg_info -Fe /usr/pkg/bin/codex)" = "$name" ]
test -s /usr/pkg/share/doc/codex-netbsd/NOTICE
test -s /usr/pkg/share/doc/codex-netbsd/LICENSE
test -s /usr/pkg/share/doc/codex-netbsd/USAGE.md
test -s /usr/pkg/share/doc/codex-netbsd/imports.txt
test -s /usr/pkg/share/doc/codex-netbsd/dependencies.json
test -s /usr/pkg/share/doc/codex-netbsd/tokio-netbsd.patch
[ "$(stat -f '%u:%g:%Sp' /usr/pkg/bin/codex)" = "0:0:-rwxr-xr-x" ]
cmp /usr/pkg/bin/codex "$dir"/codex-*-netbsd-11.1-amd64/codex

su - builder -c 'set -eu
    cd port
    export PATH=/usr/pkg/bin:/usr/bin:/bin
    export CODEX_TEST_BINARY=/usr/pkg/bin/codex
    python3.13 tests/smoke.py
    result=0
    python3.13 tests/roundtrip.py || result=1
    for trial in 1 2 3 4 5 6 7 8 9 10; do
        echo "Interactive run $trial"
        python3.13 tests/terminal.py || exit 1
    done
    exit "$result"
'

pkg_delete "$name"
test ! -e /usr/pkg/bin/codex
test ! -e /usr/pkg/share/doc/codex-netbsd/NOTICE
if pkg_info -qe "$name"; then
    echo "Package registration still present after removal." >&2
    exit 1
fi
echo "PASS  installation, ownership, binary comparison and removal"
