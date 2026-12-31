#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copy the port files into a fresh unprivileged account.
set -eu
[ "$(id -u)" = 0 ] && [ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || exit 1
dir=/home/builder/port
mkdir "$dir"
cp -R tools tests patches upstream.toml USAGE.md NOTICE "$dir/"
chown -R builder "$dir"
su - builder -c 'set -eu
    cd port
    sh tools/check-host.sh
    df -h .
'
