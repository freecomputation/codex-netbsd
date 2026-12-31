#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Link the pipe regression test to the Tokio library in the completed CLI build."""

import json
import os
from pathlib import Path
import subprocess
import tomllib


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"


def tokio_artifact():
    version = tomllib.loads((ROOT / "upstream.toml").read_text())["tokio"]["version"]
    crate = WORK / "crates" / f"tokio-{version}"
    libs = set()
    with (WORK / "artifacts.jsonl").open() as data:
        for line in data:
            event = json.loads(line)
            if (event["reason"] == "compiler-artifact" and event["target"]["name"] == "tokio"
                    and Path(event["manifest_path"]).parent == crate
                    and {"process", "io-util", "time", "rt"} <= set(event["features"])):
                libs.update(Path(name) for name in event["filenames"] if name.endswith(".rlib"))
    if len(libs) != 1:
        raise RuntimeError(f"expected one compiled Tokio library, found {libs}")
    return libs.pop()


if __name__ == "__main__":
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Use a regular account in the NetBSD build guest.")
    lib = tokio_artifact()
    binary = WORK / "check-child-pipes"
    subprocess.run(["/usr/pkg/bin/rustc", "--edition=2024", ROOT / "tests/child_pipes.rs",
                    "-L", f"dependency={lib.parent}", "--extern", f"tokio={lib}",
                    "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=30)
