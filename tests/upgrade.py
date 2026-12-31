#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compare an offline source update with a clean preparation of the same pin."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
PATHS = ("codex-rs/core/src/tools/mod.rs", "codex-rs/core/src/tools/code_mode/mod.rs")


def exercise(base):
    # Emulate a prepared tree nested inside a Git checkout. Never edit WORK.
    subprocess.run(["git", "init", "-q"], cwd=base, check=True)
    work = base / "work"
    root = work / "upstream"
    for name in PATHS:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORK / "upstream" / name, root / name)
    for name in ("upstream.toml", "tokio-netbsd.patch"):
        shutil.copyfile(WORK / name, work / name)
    new = (WORK / "netbsd.patch").read_bytes()
    split = new.index(f"diff --git a/{PATHS[0]} ".encode())
    old = new[:split]
    stamp = work / "netbsd.patch"
    stamp.write_bytes(old)
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(work))
    subprocess.run(["git", "apply", "--reverse", "-"], cwd=root, env=env, check=True,
                   input=new[split:])
    cmd = [sys.executable, ROOT / "tools/prepare.py", "--update", work]
    original = {name: (root / name).read_bytes() for name in PATHS}

    # A broken hunk must leave both the other source file and patch stamp alone.
    bad = root / PATHS[1]
    bad.write_bytes(b"local change\n")
    attempt = subprocess.run(cmd, cwd=base, capture_output=True)
    if (not attempt.returncode or stamp.read_bytes() != old
            or (root / PATHS[0]).read_bytes() != original[PATHS[0]]
            or bad.read_bytes() != b"local change\n"):
        raise RuntimeError("an incompatible update modified the tree")
    bad.write_bytes(original[PATHS[1]])

    for _ in range(2):
        subprocess.run(cmd, cwd=base, check=True)
        for name in PATHS:
            if (root / name).read_bytes() != (WORK / "upstream" / name).read_bytes():
                raise RuntimeError(f"source update differs from clean preparation: {name}")
        if stamp.read_bytes() != new:
            raise RuntimeError("patch stamp differs from clean preparation")
    print("PASS  offline source update, conflict refusal and repeat invocation")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory).resolve())
