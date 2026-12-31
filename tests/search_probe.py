#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Inspect search registration without a network search or a real account."""

from pathlib import Path
import subprocess
import tempfile

from roundtrip import DIRECT_MODEL, EXE, HOST_MODEL, local_provider, stream


class Names:
    def __init__(self):
        self.error = None
        self.names = None

    def respond(self, request):
        if self.names is not None:
            raise ValueError("unexpected second request")
        tools = list(request.get("tools") or [])
        for item in request.get("input", []):
            if item.get("type") == "additional_tools":
                tools.extend(item["tools"])
        self.names = []
        for tool in tools:
            if tool["type"] == "namespace":
                for entry in tool["tools"]:
                    self.names.append(tool["name"] + "." + entry["name"])
                    if self.names[-1] == "web.run":
                        print("Web schema keys", sorted(entry["parameters"]["properties"]))
            else:
                self.names.append(tool.get("name", tool["type"]))
        return stream(1, {"type": "message", "id": "msg_search", "role": "assistant",
                          "content": [{"type": "output_text", "text": "Probe complete."}]})


def probe(model, flags, expected):
    fixture = Names()
    with tempfile.TemporaryDirectory(prefix=".codex-probe-", dir=Path.home()) as tmp:
        with local_provider(Path(tmp).resolve(), fixture, model=model) as (project, env):
            result = subprocess.run(
                [EXE, *flags, "exec", "--ephemeral", "--skip-git-repo-check", "--json",
                 "List tools."], cwd=project, env=env, timeout=60, text=True,
                capture_output=True, stdin=subprocess.DEVNULL)
    print("Tool registration", model, flags, fixture.names)
    if result.returncode or fixture.names is None:
        raise RuntimeError(result.stderr[-1300:])
    if ("web.run" in fixture.names) != expected:
        mismatches.append([model, flags, expected])


if __name__ == "__main__":
    mismatches = []
    probe(HOST_MODEL, [], True)
    probe(HOST_MODEL, ["-c", 'web_search="disabled"'], False)
    probe(HOST_MODEL, ["-c", 'web_search="live"'], True)
    probe(HOST_MODEL, ["--enable", "code_mode_only"], False)
    probe(DIRECT_MODEL, [], False)
    probe(DIRECT_MODEL, ["--enable", "standalone_web_search"], True)
    if mismatches:
        raise RuntimeError(f"mismatched search declarations: {mismatches}")
    print("PASS  compared search registrations with and without command-line override")
