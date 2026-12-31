#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# System setup for the ephemeral GitHub Actions guest only.
set -eu

export PATH=/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin
if [ "$#" != 2 ] || [ "$1" != --disposable-guest ] ||
    [ "$(id -u)" != 0 ] || [ "$(uname -srm)" != "NetBSD 11.1 amd64" ]; then
    echo "This script requires a disposable NetBSD 11.1/amd64 CI guest." >&2
    exit 2
fi

# Minimal images may omit headers that are present on a full installation.
case "$2" in
    build|runtime) ;;
    *) echo 'Expected build or runtime guest.' >&2; exit 2 ;;
esac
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

if [ "$2" = build ]; then
    [ -e /usr/include/stdio.h ] && [ -x /usr/bin/cc ] || install_set comp
    [ -e /usr/X11R7/lib/libX11.so.7 ] || install_set xbase
    [ -e /usr/X11R7/include/X11/Xlib.h ] || install_set xcomp
fi

# NetBSD 11.1 shares the 11.0 package ABI. Use the quarterly directory
# directly because pkg_add can fail to resolve the 11.1 redirect.
export PKG_PATH=https://cdn.NetBSD.org/pub/pkgsrc/packages/NetBSD/x86_64/11.0_2026Q4/All
if ! command -v pkgin >/dev/null; then
    ftp -o summary.gz "$PKG_PATH/pkg_summary.gz"
    pkgin_version=$(gzip -dc summary.gz | awk -F= '/^PKGNAME=pkgin-[0-9]/ { print $2 }' | sort | tail -n 1)
    case "$pkgin_version" in pkgin-[0-9]*) ;; *) echo "pkgin is missing" >&2; exit 1;; esac
    ftp -o pkgin.tgz "$PKG_PATH/$pkgin_version.tgz"
    pkg_add ./pkgin.tgz
fi
printf '%s\n' "$PKG_PATH" > /usr/pkg/etc/pkgin/repositories.conf
pkgin -y update
if [ "$2" = build ]; then
    set -- rust clang cmake gmake pkgconf rust-bindgen protobuf perl
else
    # Install only the runtime and test dependencies in this guest.
    set --
    command -v tmux >/dev/null || set -- tmux
fi
pkgin -y install git-base python313 bash ripgrep "$@" || {
    tail -n 80 /var/db/pkgin/pkg_install-err.log >&2 || true
    exit 1
}

# Keep workspace ownership and build-time code execution out of the root account.
useradd -m -s /bin/sh builder
df -h /home /var/tmp
