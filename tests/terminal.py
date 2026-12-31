#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify one approval, one file edit and a rendered reply in a private tmux server."""

import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import tempfile
import time

from roundtrip import (CALL, DIRECT_MODEL, EDIT, EXE, HOST_MODEL, Exchange, edit_output,
                       local_provider, request_edit, stream, tool_names)


class TerminalExchange:
    def __init__(self, *, check_shell=False):
        self.answer = "terminal-" + secrets.token_hex(8)
        self.nonce = secrets.token_hex(8)
        self.shell = Exchange(self.nonce, HOST_MODEL) if check_shell else None
        self.prompt = "Check the OS and update challenge.txt."
        self.approved = False
        self.error = None
        self.received = False
        self.background = 0

    def background_reply(self, text):
        self.background += 1
        if self.background > 4:
            raise ValueError("unexpected number of background requests")
        return stream(10 + self.background, {"type": "message", "id": "msg_background",
                      "role": "assistant", "content": [{"type": "output_text", "text": text}]})

    def respond(self, request):
        # The read-only title turn can race the interactive turn. It quotes the
        # same prompt and can advertise tools, but requires a structured title.
        fmt = (request.get("text") or {}).get("format") or {}
        print("Loopback turn", request.get("model"), "structured:", fmt.get("type"),
              "title:", "title" in fmt.get("schema", {}).get("properties", {}),
              "foreground started:", self.received,
              "tools:", len(tool_names(request)), flush=True)
        if (fmt.get("type") == "json_schema"
                and "title" in fmt.get("schema", {}).get("properties", {})):
            return self.background_reply(json.dumps({"title": "Check NetBSD tools"}))
        items = request.get("input", [])
        edited = any(item.get("call_id") == EDIT and item.get("type") == "custom_tool_call_output"
                     for item in items if isinstance(item, dict))
        if self.shell and self.shell.calls == 1 and any(
            isinstance(item, dict) and item.get("type") == "function_call_output"
            and item.get("call_id") == CALL for item in items
        ):
            # Check actual command output before asking for the interactive patch.
            return self.shell.respond(request)
        # Auxiliary requests must never receive a tool call or the proof of a reply.
        if not edited and (self.received or not tool_names(request)):
            return self.background_reply("NetBSD test session")
        if not self.received:
            # Only a matching user text part can begin the interactive exchange.
            if not any(
                part.get("type") == "input_text" and part.get("text") == self.prompt
                for item in items if isinstance(item, dict) and item.get("role") == "user"
                for part in item.get("content", []) if isinstance(part, dict)
            ):
                raise ValueError("missing initial terminal prompt: " + repr([
                    (item.get("role"), item.get("type"),
                     [(part.get("type"), len(part.get("text", "")),
                       self.prompt in part.get("text", "")) for part in item.get("content", [])
                      if isinstance(part, dict)])
                    for item in items if isinstance(item, dict)]))
            self.received = True
            if self.shell:
                return self.shell.respond(request)
            return request_edit(1, self.nonce)
        if self.shell and self.shell.calls != 2:
            raise ValueError("missing native shell result before the approved edit")
        result = edit_output(request)
        if not self.approved or "challenge.txt" not in result or "rejected" in result:
            raise ValueError(f"expected one approved edit: {result[:600]}")
        return stream(3 if self.shell else 2, {"type": "message", "id": "msg_terminal", "role": "assistant",
                          "content": [{"type": "output_text", "text": self.answer}]})


def exercise(base, *, model):
    fixture = TerminalExchange(check_shell=model == HOST_MODEL)
    with local_provider(base, fixture, model=model) as (project, env):
        env.update(TERM="xterm-256color", LANG="en_US.UTF-8")
        socket = base / "tmux.sock"
        status = base / "exit-code"
        target = project / "challenge.txt"
        original = (fixture.nonce + "\n").encode()
        target.write_bytes(original)

        def tmux(*args, check=True):
            return subprocess.run(
                ["tmux", "-u", "-S", str(socket), "-f", "/dev/null", *args],
                cwd=project, env=env, text=True, capture_output=True,
                timeout=10, check=check,
            ).stdout

        # Leave a shell open after the program exits so a failure is inspectable.
        launch = shlex.join([str(EXE), "--no-alt-screen", fixture.prompt])
        launch += f'; echo "$?" > {shlex.quote(str(status))}; exec /bin/sh'
        try:
            tmux("new-session", "-d", "-s", "probe", "-x", "132", "-y", "45", launch)
            kept_model = False
            end = time.monotonic() + 60
            while True:
                pane = tmux("capture-pane", "-p", "-t", "probe", "-S", "-100")
                # A fresh home can trigger an upgrade prompt for the fixture model.
                if (not kept_model and not fixture.received and "1. Try new model" in pane
                        and "2. Use existing model" in pane):
                    tmux("send-keys", "-t", "probe", "2")
                    kept_model = True
                if fixture.received and not fixture.approved and all(label in pane for label in (
                    "Would you like to make the following edits?", f"Destination: {target}",
                    f"+verified {fixture.nonce}", "1. Yes, proceed (y)"
                )):
                    if target.read_bytes() != original:
                        raise RuntimeError("file changed before approval")
                    fixture.approved = True
                    tmux("send-keys", "-t", "probe", "y")
                if fixture.approved and fixture.answer in pane:
                    break
                if fixture.error or status.exists() or time.monotonic() >= end:
                    reason = f"terminal reply was not displayed\n{pane[-2400:]}"
                    raise RuntimeError(reason) from fixture.error
                time.sleep(0.3)
            if target.read_bytes() != b"verified " + original:
                raise RuntimeError("approved patch did not produce the expected file contents")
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
    if fixture.shell:
        print(f"PASS  {model} interactive native shell, core limit and random file read")
    print(f"PASS  {model} terminal startup, patch approval, file contents, rendered reply and /quit")


if __name__ == "__main__":
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Use a disposable NetBSD guest as a regular user.")
    # Release binaries require a CODEX_HOME outside the system temp directory.
    for model in (DIRECT_MODEL, HOST_MODEL):
        with tempfile.TemporaryDirectory(prefix=".codex-test-", dir=Path.home()) as directory:
            exercise(Path(directory).resolve(), model=model)
