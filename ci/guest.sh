#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Diagnose command launch reliability with our previous 0.180.0 archive.
set -eu
export PATH=/usr/pkg/bin:/usr/pkg/sbin:/bin:/sbin:/usr/bin:/usr/sbin
if [ "$(id -u)" -eq 0 ]; then
    [ "$(uname -srm)" = "NetBSD 11.1 amd64" ] || exit 1
    dir=/home/builder/port
    mkdir "$dir"
    cp -R tests bundle ci "$dir/"
    chown -R builder "$dir"
    exec su - builder -c 'cd port && sh ci/guest.sh'
fi
umask 077
name=codex-0.180.0-netbsd-11.1-amd64
archive=bundle/$name.tar.gz
[ "$(cksum -q -a SHA256 "$archive")" = 87b7ea5597011bebf23bfa755de770cbeacc919bea7106cc25b075d190de8fad ]
tar -xzf "$archive"
ulimit -c 0
uname -srm
ulimit -a
sysctl hw.ncpu
"$PWD/$name/codex" --version
cat > traced <<'TRACE'
#!/bin/sh
exec /usr/bin/ktrace -i -t c -f /home/builder/port/spawn.trace /home/builder/port/codex-0.180.0-netbsd-11.1-amd64/codex "$@"
TRACE
chmod 700 traced
errors=0
traced_errors=0
round=1
while [ "$round" -le 60 ]; do
    rm -f spawn.trace
    if [ "$round" -le 20 ]; then
        export CODEX_TEST_BINARY="$PWD/$name/codex"
    else
        export CODEX_TEST_BINARY="$PWD/traced"
    fi
    if python3.13 tests/roundtrip.py >result.log 2>&1; then
        printf 'Launch %d passed\n' "$round"
    else
        errors=$((errors + 1))
        echo "Launch $round failed"
        if [ "$errors" -le 3 ]; then cat result.log; fi
        if [ -s spawn.trace ]; then
            traced_errors=$((traced_errors + 1))
            if [ "$traced_errors" -le 2 ]; then
                kdump -t c -f spawn.trace > calls.log
                grep -i -B 5 -A 3 -E 'bad file descriptor|errno 9 |Err#9|EBADF' calls.log | tail -120 || true
                grep -E 'CALL  .*([vf]+ork|posix_spawn|execve|setsid)|RET  .*([vf]+ork|posix_spawn|execve|setsid)' calls.log | tail -42 || true
            fi
        elif [ "$round" -gt 20 ]; then
            echo "Trace could not be recorded"
            cat result.log
            exit 1
        fi
    fi
    round=$((round + 1))
done
echo "$errors failures in 60 launches, $traced_errors failures with syscall tracing"
[ "$errors" -eq 0 ]
