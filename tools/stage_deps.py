# SPDX-License-Identifier: Apache-2.0
"""Give the four patched dependencies checkout-independent Cargo identities."""
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile

ORIGINAL = 'c410f0b54b58f693679251781be3dbcf6fc25e61ac1df387fe62e04a1d206e4b'
STAGED = 'f208ca27f7ab57294c04a580bf16c2921d23259f269aa3ca0c45466ff3d6be01'
CRATES = 'd14b5113be3e09b9f0a927e12fffb48a323074aabcf8f41c45c9ed1a6c325a04'


def fingerprint(root):
    digest = sha256()
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError('unexpected entry in local dependencies')
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b'\0')
            digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def stage(work):
    source = work / 'crates'
    workspace = work / 'upstream/codex-rs'
    dest = workspace / 'netbsd-crates'
    manifest = workspace / 'Cargo.toml'
    for path in (work, source, workspace.parent, workspace, dest, manifest):
        if path.is_symlink():
            raise ValueError('unexpected link in prepared workspace')
    old = manifest.read_bytes()
    if sha256(old).hexdigest() not in (ORIGINAL, STAGED):
        raise ValueError('unexpected prepared manifest')
    new = old
    if sha256(old).hexdigest() == ORIGINAL:
        new = old.replace(b'[workspace]\n', b'[workspace]\nexclude = ["netbsd-crates"]\n')
        new = new.replace(b'"../../crates/', b'"netbsd-crates/')
    if sha256(new).hexdigest() != STAGED or fingerprint(source) != CRATES:
        raise ValueError('unexpected manifest or dependency content')
    with tempfile.TemporaryDirectory(dir=workspace) as tmp:
        if not dest.exists():
            copy = Path(tmp) / dest.name
            shutil.copytree(source, copy, symlinks=True)
            if fingerprint(copy) != CRATES:
                raise ValueError('dependency copy changed')
            copy.rename(dest)
        elif fingerprint(dest) != CRATES:
            raise ValueError('unexpected existing dependency copy')
        if old != new:
            candidate = Path(tmp) / manifest.name
            candidate.write_bytes(new)
            candidate.replace(manifest)


if __name__ == '__main__':
    stage(Path(__file__).resolve().parents[1] / 'work')
