#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check command execution and unattended patch refusal with a loopback provider."""

import argparse
from contextlib import contextmanager
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading


DEFAULT = Path(__file__).resolve().parents[1] / "work/target/release/codex"
EXE = Path(os.environ.get("CODEX_TEST_BINARY", DEFAULT)).resolve()
# These two entries in the pinned model catalog differ in how they expose tools.
DIRECT_MODEL = "gpt-5.5"
HOST_MODEL = "gpt-6.3-astra"
CALL = "call_netbsd"
EDIT = "call_patch"
COMMAND = "echo core-limit=$(ulimit -c) && uname -srm && cat challenge.txt"
ANSWER = "Native command and approval policy verified."


def stream(number, item):
    response = {"id": f"resp_{number}"}
    events = [
        {"type": "response.created", "response": response},
        {"type": "response.output_item.done", "item": item},
        {"type": "response.completed", "response": dict(response, usage={
            "input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
        })},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def tool_names(request):
    """Read top-level tools and the default namespace in Responses Lite."""
    tools = list(request.get("tools") or [])
    for item in request.get("input", []):
        if isinstance(item, dict) and item.get("type") == "additional_tools":
            tools.extend(item["tools"])
    names = set()
    for tool in tools:
        if tool.get("type") == "namespace":
            if tool.get("name") == "functions":
                names.update(entry["name"] for entry in tool["tools"])
        elif "name" in tool:
            names.add(tool["name"])
    return names


def request_edit(number, challenge):
    patch = (
        "*** Begin Patch\n*** Update File: challenge.txt\n@@\n"
        f"-{challenge}\n+verified {challenge}\n*** End Patch"
    )
    return stream(number, {"type": "custom_tool_call", "call_id": EDIT,
                           "name": "apply_patch", "input": patch})


def edit_output(request):
    results = [item for item in request["input"]
               if item.get("type") == "custom_tool_call_output"
               and item.get("call_id") == EDIT]
    if len(results) != 1:
        raise ValueError("no unique result for the file edit")
    output = results[0]["output"]
    return output if isinstance(output, str) else json.dumps(output)


class Exchange:
    """Check a real command and ensure unattended patches still need approval."""

    def __init__(self, challenge, model=None):
        self.model = model
        self.challenge = challenge
        self.calls = 0
        self.error = None

    def respond(self, request):
        if not self.calls:
            names = tool_names(request)
            if self.model and request.get("model") != self.model:
                raise ValueError(f"unexpected model: {request.get('model')}")
            if self.model == HOST_MODEL and "exec" in names:
                raise ValueError("advertised Code Mode without a local host")
            if "exec_command" in names:
                tool, args = "exec_command", {"cmd": COMMAND, "login": False}
            elif "shell_command" in names:
                tool, args = "shell_command", {"command": COMMAND, "login": False}
            else:
                raise ValueError(f"no direct shell tool in {names}")
            self.calls = 1
            return stream(1, {"type": "function_call", "call_id": CALL,
                              "name": tool, "arguments": json.dumps(args)})
        if self.calls == 2:
            result = edit_output(request)
            # An unattended CLI can reject the patch before asking, or fail
            # to obtain approval. Both must leave the file untouched.
            refused = "patch rejected" in result and "approval settings" in result
            if not refused and result != "approval request failed":
                raise ValueError(f"expected an unattended patch rejection: {result[:600]}")
            self.calls = 3
            return stream(3, {"type": "message", "id": "msg_test", "role": "assistant",
                              "content": [{"type": "output_text", "text": ANSWER}]})
        if self.calls != 1:
            raise ValueError("unexpected extra response request")
        results = [item["output"] for item in request["input"]
                   if item.get("type") == "function_call_output" and item.get("call_id") == CALL]
        if len(results) != 1:
            raise ValueError("no unique result for the native command")
        output = json.dumps(results[0])
        if not all(word in output for word in ("NetBSD 11.1 amd64", "core-limit=0", self.challenge)):
            raise ValueError(f"unexpected native command result: {output[:600]}")
        self.calls = 2
        return request_edit(2, self.challenge)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        fixture = self.server.fixture
        try:
            self.connection.settimeout(10)
            if self.path != "/v1/responses" or self.headers.get("Authorization"):
                raise ValueError("unexpected request path or credentials")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size < 8 * 1024 * 1024:
                raise ValueError("invalid request size")
            body = fixture.respond(json.loads(self.rfile.read(size)))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            fixture.error = exc
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def local_provider(base, fixture, *, model=DIRECT_MODEL):
    home, project = base / "home", base / "project"
    config = home / ".codex"
    config.mkdir(parents=True, mode=0o700)
    project.mkdir()
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.fixture = fixture
        port = server.server_port
        (config / "config.toml").write_text(f'''
model_provider = "loopback"
model = {json.dumps(model)}
check_for_update_on_startup = false

[projects.{json.dumps(str(project))}]
trust_level = "trusted"

[analytics]
enabled = false

[model_providers.loopback]
name = "Loopback test"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
supports_standalone_web_search = true
request_max_retries = 0
stream_max_retries = 0
''')
        env = {"HOME": str(home), "CODEX_HOME": str(config), "TERM": "dumb",
               "PATH": "/usr/pkg/bin:/usr/bin:/bin", "SHELL": "/usr/pkg/bin/bash",
               "CODEX_NETBSD_ACK_NO_SANDBOX": "1", "LANG": "C",
               "NO_PROXY": "127.0.0.1,localhost"}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield project, env
        finally:
            server.shutdown()
            thread.join()
    if fixture.error:
        raise RuntimeError("invalid Responses exchange") from fixture.error
    if (config / "auth.json").exists():
        raise RuntimeError("unexpected credentials in the test home")


def exercise(base, *, model=DIRECT_MODEL):
    nonce = secrets.token_hex(16)
    fixture = Exchange(nonce, model)
    with local_provider(base, fixture, model=model) as (project, env):
        (project / "challenge.txt").write_text(nonce + "\n")
        last = project / "answer.txt"
        result = subprocess.run(
            [EXE, "exec", "--ephemeral", "--skip-git-repo-check", "--json",
             "--output-last-message", last, "Check the OS and request an edit to challenge.txt."],
            cwd=project, env=env, timeout=100, capture_output=True, text=True,
            stdin=subprocess.DEVNULL,
        )
    if result.returncode or fixture.calls != 3:
        raise RuntimeError(f"exec returned {result.returncode} after {fixture.calls} requests\n"
                           f"{result.stderr[-1800:]}\n{result.stdout[-1800:]}")
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    if not any(e["type"] == "turn.completed" for e in events) or last.read_text().strip() != ANSWER:
        raise RuntimeError("missing final message or turn completion")
    if (project / "challenge.txt").read_bytes() != f"{nonce}\n".encode():
        raise RuntimeError("an unapproved edit changed the test file")


class RequiredHost:
    """Inspect the tool list without running anything in a host-only session."""

    def __init__(self):
        self.error = None
        self.received = False

    def respond(self, request):
        names = tool_names(request)
        if self.received or request.get("model") != HOST_MODEL:
            raise ValueError("expected one request for the host-only model")
        if not {"exec", "wait"} <= names or names & {"shell_command", "exec_command"}:
            raise ValueError(f"explicit Code Mode requirement was not preserved: {names}")
        self.received = True
        return stream(1, {"type": "message", "id": "msg_policy", "role": "assistant",
                          "content": [{"type": "output_text", "text": "Tool list checked."}]})


def check_required_host(base, flags):
    fixture = RequiredHost()
    with local_provider(base, fixture, model=HOST_MODEL) as (project, env):
        result = subprocess.run(
            [EXE, *flags, "exec", "--ephemeral", "--skip-git-repo-check", "--json",
             "List the available tools."],
            cwd=project, env=env, timeout=100, capture_output=True, text=True,
            stdin=subprocess.DEVNULL,
        )
    if result.returncode or not fixture.received:
        raise RuntimeError(f"host-only check failed: {result.stderr[-1800:]}\n{result.stdout[-1800:]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=1, help="independent sessions to test")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    if os.uname().sysname != "NetBSD" or os.geteuid() == 0:
        raise SystemExit("Use a disposable NetBSD guest as a regular user.")
    # Release binaries require a CODEX_HOME outside the system temp directory.
    for attempt in range(1, args.repeat + 1):
        with tempfile.TemporaryDirectory(prefix=".codex-test-", dir=Path.home()) as directory:
            try:
                exercise(Path(directory))
            except Exception as exc:
                exc.add_note(f"session {attempt} of {args.repeat}")
                raise
    print(f"PASS  {args.repeat} session(s): native command, core limit, read, patch refusal, reply")
    with tempfile.TemporaryDirectory(prefix=".codex-test-", dir=Path.home()) as directory:
        exercise(Path(directory), model=HOST_MODEL)
    print(f"PASS  {HOST_MODEL} catalog requested code_mode_only, direct shell and patch refusal")
    for flags in (["--enable", "code_mode_only"],
                  ["-c", "features.code_mode_host.disable_in_process_fallback=true"]):
        with tempfile.TemporaryDirectory(prefix=".codex-test-", dir=Path.home()) as directory:
            check_required_host(Path(directory), flags)
        print(f"PASS  no direct shell with {' '.join(flags)}")
