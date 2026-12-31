#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Exercise the CLI without a login, API key, remote repository or live model."""

import os
from pathlib import Path
import subprocess
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "work/target/release/codex"
VERSION = tomllib.loads((ROOT / "upstream.toml").read_text())["codex"]["version"]


def check(home, args, expected, *, success=True, acknowledge=False):
    env = {"HOME": str(home), "CODEX_HOME": str(home / ".codex"),
           "PATH": "/usr/pkg/bin:/usr/bin:/bin", "TERM": "dumb", "LANG": "C"}
    if acknowledge:
        env["CODEX_NETBSD_ACK_NO_SANDBOX"] = "1"
    proc = subprocess.run([EXE, *args], cwd=home, env=env, timeout=45,
                          capture_output=True, stdin=subprocess.DEVNULL, text=True)
    output = proc.stdout + proc.stderr
    if proc.returncode < 0 or (proc.returncode == 0) != success or expected not in output:
        raise RuntimeError(f"{args} returned {proc.returncode}\n{output}")
    print(f"PASS  codex {' '.join(args)}")


def main():
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Run the smoke test as an unprivileged NetBSD user.")
    with tempfile.TemporaryDirectory() as scratch:
        home = Path(scratch)
        check(home, ["--version"], f"codex-cli {VERSION}")
        check(home, ["--help"], "independent NetBSD build")
        check(home, ["exec", "--help"], "--skip-git-repo-check")
        check(home, ["login", "--help"], "--device-auth")
        check(home, ["exec", "probe"], "CODEX_NETBSD_ACK_NO_SANDBOX", success=False)
        check(home, ["sandbox", "--", "true"], "not supported on this operating system",
              success=False, acknowledge=True)
        if (home / ".codex/auth.json").exists():
            raise RuntimeError("unexpected credential file")


if __name__ == "__main__":
    main()
