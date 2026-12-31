#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Start the real terminal UI in a private tmux server and verify a model reply."""

import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import tempfile
import time

from roundtrip import EXE, local_provider, stream


class TerminalExchange:
    def __init__(self):
        self.answer = "terminal-" + secrets.token_hex(8)
        self.prompt = "Test the terminal reply."
        self.error = None
        self.received = False

    def respond(self, request):
        if self.prompt not in json.dumps(request.get("input", [])):
            raise ValueError("missing initial terminal prompt")
        self.received = True
        return stream(1, {"type": "message", "id": "msg_terminal", "role": "assistant",
                          "content": [{"type": "output_text", "text": self.answer}]})


def exercise(base):
    fixture = TerminalExchange()
    with local_provider(base, fixture) as (project, env):
        env.update(TERM="xterm-256color", LANG="en_US.UTF-8")
        socket = base / "tmux.sock"
        status = base / "exit-code"

        def tmux(*args, check=True):
            return subprocess.run(
                ["tmux", "-u", "-S", str(socket), "-f", "/dev/null", *args],
                cwd=project, env=env, text=True, capture_output=True,
                timeout=10, check=check,
            ).stdout

        # Leave a shell open after the program exits so a failure is inspectable.
        launch = shlex.join([str(EXE), "--no-daemon", "--no-alt-screen", fixture.prompt])
        launch += f'; echo "$?" > {shlex.quote(str(status))}; exec /bin/sh'
        try:
            tmux("new-session", "-d", "-s", "probe", "-x", "132", "-y", "45", launch)
            end = time.monotonic() + 90
            while True:
                pane = tmux("capture-pane", "-p", "-t", "probe", "-S", "-100")
                if fixture.received and fixture.answer in pane:
                    break
                if fixture.error or status.exists() or time.monotonic() >= end:
                    reason = f"terminal reply was not displayed\n{pane[-2400:]}"
                    raise RuntimeError(reason) from fixture.error
                time.sleep(0.3)
            tmux("send-keys", "-t", "probe", "-l", "/quit")
            time.sleep(0.3)
            tmux("send-keys", "-t", "probe", "Enter")
            end = time.monotonic() + 20
            while not status.exists() and time.monotonic() < end:
                time.sleep(0.2)
            if not status.exists() or status.read_text().strip() != "0":
                pane = tmux("capture-pane", "-p", "-t", "probe")
                raise RuntimeError(f"terminal did not exit cleanly\n{pane[-1600:]}")
        finally:
            tmux("kill-server", check=False)
    print("PASS  terminal startup, prompt, rendered loopback reply and /quit")


if __name__ == "__main__":
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Use a disposable NetBSD guest as a regular user.")
    # Release binaries require a CODEX_HOME outside the system temp directory.
    with tempfile.TemporaryDirectory(prefix=".codex-test-", dir=Path.home()) as directory:
        exercise(Path(directory).resolve())
