#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reproduce host-only routing with the original NetBSD CLI and a loopback provider."""

import json
import os
from pathlib import Path
import shlex
import tempfile

import roundtrip
import terminal


def main():
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Run as a regular NetBSD user.")
    with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
        base = Path(tmp)
        # No overrides. The original CLI should offer exec and wait, not shell commands.
        roundtrip.check_required_host(base / "original", [])
        print("REPRODUCED  missing direct shell on the original binary", flush=True)
        roundtrip.check_required_host(base / "user", ["--enable", "code_mode_only"])
        roundtrip.check_required_host(
            base / "strict", ["-c", "features.code_mode_host.disable_in_process_fallback=true"]
        )
        print("PASS  the original host-only requirements are recognized", flush=True)

        # Keep the same model and wire format, changing only its tool mode locally.
        models = json.loads(Path("models.json").read_text())["models"]
        host_model = next(m for m in models if m["slug"] == roundtrip.HOST_MODEL)
        if host_model["tool_mode"] != "code_mode_only" or not host_model["use_responses_lite"]:
            raise ValueError("the pinned catalog does not exercise the reported case")
        for model in models:
            if model.get("tool_mode") == "code_mode_only":
                model["tool_mode"] = "direct"
        catalog = base / "models.json"
        catalog.write_text(json.dumps({"models": models}))
        launcher = base / "codex"
        cmd = shlex.join([str(roundtrip.EXE), "-c", "model_catalog_json=" + json.dumps(str(catalog))])
        launcher.write_text(f'#!/bin/sh\nexec {cmd} "$@"\n')
        launcher.chmod(0o700)
        roundtrip.EXE = launcher
        roundtrip.exercise(base / "direct", model=roundtrip.HOST_MODEL)
        print("PASS  same executable and model with direct tools, native shell and patch refusal",
              flush=True)
        terminal.EXE = launcher
        terminal.exercise(base / "ui", model=roundtrip.HOST_MODEL)


if __name__ == "__main__":
    main()
