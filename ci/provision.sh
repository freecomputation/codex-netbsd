#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# System setup for the ephemeral GitHub Actions guest only.
set -eu

export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
if [ "$#" != 1 ] || [ "$1" != --disposable-guest ] ||
    [ "$(id -u)" != 0 ] || [ "$(uname -srm)" != "NetBSD 11.1 amd64" ]; then
    echo "This script requires a disposable NetBSD 11.1/amd64 CI guest." >&2
    exit 2
fi

# Minimal images may omit headers that are present on a full installation.
sets=https://cdn.NetBSD.org/pub/NetBSD/NetBSD-11.1/amd64/binary/sets
scratch=$(mktemp -d /var/tmp/codex-sets.XXXXXXXX)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"

install_set() {
    [ -f SHA512 ] || ftp -o SHA512 "$sets/SHA512"
    for archive in "$1.tar.xz" "$1.tgz"; do
        digest=$(awk -v name="($archive)" '$1 == "SHA512" && $2 == name {print $4}' SHA512)
        [ -n "$digest" ] || continue
        [ "${#digest}" -eq 128 ] || return 1
        ftp -o "$archive" "$sets/$archive"
        [ "$(cksum -q -a SHA512 "$archive")" = "$digest" ] || return 1
        tar -xpf "$archive" -C /
        rm "$archive"
        return 0
    done
    echo "Release set $1 is missing from SHA512" >&2
    return 1
}

[ -e /usr/include/stdio.h ] && [ -x /usr/bin/cc ] || install_set comp
[ -e /usr/X11R7/lib/libX11.so.7 ] || install_set xbase
[ -e /usr/X11R7/include/X11/Xlib.h ] || install_set xcomp

export PKG_PATH=https://cdn.NetBSD.org/pub/pkgsrc/packages/NetBSD/x86_64/11.1/All
command -v pkgin >/dev/null || pkg_add pkgin
printf '%s\n' "$PKG_PATH" > /usr/pkg/etc/pkgin/repositories.conf
pkgin -y update
pkgin -y install rust clang cmake gmake pkgconf rust-bindgen protobuf \
    git-base python313 perl bash ripgrep

# Keep workspace ownership and build-time code execution out of the root account.
useradd -m -s /bin/sh builder
df -h /home /var/tmp
