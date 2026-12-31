#!/usr/bin/env python3.13
# SPDX-License-Identifier: Apache-2.0
"""Create a deterministic optional CLI archive from a completed frozen build."""
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from package import ROOT, WORK, WORKSPACE, SOURCE, PIN, capture, digest, notices

EPOCH = 1796083200


def clean(info):
    if not (info.isfile() or info.isdir()):
        raise ValueError(f'unexpected archive entry {info.name}')
    info.uid = info.gid = 0
    info.uname, info.gname = 'root', 'wheel'
    info.mode = 0o755 if info.isdir() or info.name == 'codex-netbsd/codex' else 0o644
    info.mtime = EPOCH
    info.pax_headers = {}
    return info


def build():
    if os.geteuid() == 0 or capture('uname', '-srm') != 'NetBSD 11.1 amd64':
        raise RuntimeError('use an ordinary NetBSD 11.1 amd64 account')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT):
        raise RuntimeError('commit the port sources and start from a clean checkout')
    for path in (ROOT/'upstream.toml', ROOT/'patches/netbsd.patch', ROOT/'patches/tokio-netbsd.patch'):
        if digest(path) != digest(WORK/path.name):
            raise RuntimeError(f'prepared source drift in {path.name}')
    if not (ROOT/'NOTICE').read_bytes().startswith((SOURCE/'NOTICE').read_bytes()):
        raise RuntimeError('incomplete upstream notices')
    os.environ.update(CARGO_HOME=str(WORK/'cargo-home'), CARGO_NET_OFFLINE='true')
    out = ROOT/'out'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)/'codex-netbsd'
        stage.mkdir()
        exe = stage/'codex'
        shutil.copyfile(WORK/'target/release/codex', exe)
        exe.chmod(0o755)
        if 'not found' in capture('ldd', exe) or PIN['version'] not in capture(exe, '--version'):
            raise RuntimeError('unexpected executable version or libraries')
        for path in (SOURCE/'LICENSE', ROOT/'NOTICE', ROOT/'USAGE.md', ROOT/'upstream.toml',
                     ROOT/'patches/netbsd.patch', ROOT/'patches/tokio-netbsd.patch', WORKSPACE/'Cargo.lock'):
            shutil.copyfile(path, stage/path.name)
        notices(stage)
        (stage/'PORT_COMMIT').write_text(revision+'\n')
        blocked = [os.fsencode(ROOT), os.fsencode(Path.home()) + b'/']
        with (stage/'SHA256').open('x') as output:
            for path in sorted(stage.rglob('*')):
                if not path.is_file() or path == stage/'SHA256':
                    continue
                data = path.read_bytes()
                if any(token in data for token in blocked):
                    raise RuntimeError(f'private path in {path.name}, rebuild with tools/rebuild-media.sh')
                print(f'SHA256 ({path.relative_to(stage)}) = {digest(path)}', file=output)
        name = 'codex-media.tar.gz'
        candidate = Path(tmp)/name
        with candidate.open('xb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb',
                mtime=EPOCH, compresslevel=6) as stream, tarfile.open(fileobj=stream, mode='w|') as tar:
            tar.add(stage, arcname=stage.name, filter=clean)
        if (out/name).exists():
            if digest(candidate) != digest(out/name):
                raise RuntimeError('media archive differs from the existing build. Preserve and investigate it.')
        else:
            os.link(candidate, out/name)
        print(f'SHA256 ({name}) = {digest(out/name)}')


if __name__ == '__main__':
    build()
