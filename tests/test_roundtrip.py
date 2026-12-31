# SPDX-License-Identifier: Apache-2.0
"""The loopback fixture must check the actual tool output before it can pass."""

import unittest

from roundtrip import ANSWER, CALL, COMMAND, EDIT, HOST_MODEL, Exchange, RequiredHost, tool_names
from terminal import StablePrompt, TerminalExchange


class ExchangeTests(unittest.TestCase):
    def test_command_and_reply(self):
        for name in ("shell_command", "exec_command"):
            fixture = Exchange("nonce")
            request = fixture.respond({"tools": [{"name": name}]})
            self.assertIn(COMMAND.encode(), request)
            response = fixture.respond({"input": [
                {"type": "function_call_output", "call_id": CALL,
                 "output": "core-limit=0 NetBSD 11.1 amd64\nnonce"},
            ]})
            self.assertIn(b"apply_patch", response)
            self.assertIn(b"+verified nonce", response)
            final = fixture.respond({"input": [
                {"type": "custom_tool_call_output", "call_id": EDIT,
                 "output": "patch rejected: rejected by user approval settings"},
            ]})
            self.assertIn(ANSWER.encode(), final)
            self.assertEqual(fixture.calls, 3)

    def test_responses_lite_declarations(self):
        namespace = {"type": "namespace", "name": "functions",
                     "tools": [{"name": "exec_command"}, {"name": "apply_patch"}]}
        unrelated = {"type": "namespace", "name": "plugin", "tools": [{"name": "exec"}]}
        request = {"model": HOST_MODEL, "input": [
            {"type": "message", "tools": [{"name": "wait"}]},
            {"type": "additional_tools", "tools": [unrelated, namespace]}]}
        self.assertEqual(tool_names(request), {"exec_command", "apply_patch"})
        self.assertIn(COMMAND.encode(), Exchange("nonce", HOST_MODEL).respond(request))

    def test_host_model_needs_direct_tools_when_host_is_missing(self):
        fixture = Exchange("nonce", HOST_MODEL)
        for name in ["exec", "shell_command"]:
            with self.assertRaisesRegex(ValueError, "unexpected model"):
                fixture.respond({"model": "other", "tools": [{"name": name}]})
        with self.assertRaisesRegex(ValueError, "without a local host"):
            fixture.respond({"model": HOST_MODEL, "tools": [{"name": "exec"}]})
        response = fixture.respond({"model": HOST_MODEL, "tools": [{"name": "exec_command"}]})
        self.assertIn(COMMAND.encode(), response)

    def test_required_host_rejects_direct_tools(self):
        fixture = RequiredHost()
        names = [{"name": "exec"}, {"name": "wait"}]
        for invalid in [names[:1], names + [{"name": "shell_command"}],
                        names + [{"name": "exec_command"}]]:
            with self.assertRaisesRegex(ValueError, "requirement"):
                fixture.respond({"model": HOST_MODEL, "tools": invalid})
        fixture.respond({"model": HOST_MODEL, "tools": names})
        self.assertTrue(fixture.received)

    def test_incomplete_edit_is_rejected(self):
        fixture = Exchange("nonce")
        fixture.respond({"tools": [{"name": "exec_command"}]})
        fixture.respond({"input": [
            {"type": "function_call_output", "call_id": CALL,
             "output": "core-limit=0 NetBSD 11.1 amd64 nonce"},
        ]})
        with self.assertRaisesRegex(ValueError, "file edit"):
            fixture.respond({"input": []})
        with self.assertRaisesRegex(ValueError, "unattended patch"):
            fixture.respond({"input": [
                {"type": "custom_tool_call_output", "call_id": EDIT, "output": "Success"},
            ]})
        self.assertEqual(fixture.calls, 2)
        final = fixture.respond({"input": [
            {"type": "custom_tool_call_output", "call_id": EDIT,
             "output": "approval request failed"},
        ]})
        self.assertIn(ANSWER.encode(), final)

    def test_reject_wrong_system_limit_or_stale_file(self):
        for output in ("core-limit=0 Linux x86_64 nonce", "core-limit=0 NetBSD 11.1 amd64 old",
                       "core-limit=unlimited NetBSD 11.1 amd64 nonce"):
            fixture = Exchange("nonce")
            fixture.respond({"tools": [{"name": "exec_command"}]})
            with self.assertRaisesRegex(ValueError, "unexpected native command result"):
                fixture.respond({"input": [
                    {"type": "function_call_output", "call_id": CALL, "output": output},
                ]})
            self.assertEqual(fixture.calls, 1)


def user_message(text):
    return {"type": "message", "role": "user",
            "content": [{"type": "input_text", "text": text}]}


class TerminalTests(unittest.TestCase):
    def test_partial_or_interrupted_approval_must_settle_again(self):
        prompt = StablePrompt("Destination: challenge.txt", "1. Yes, proceed (y)")
        pane = "Destination: challenge.txt\n1. Yes, proceed (y)"
        self.assertFalse(prompt.ready(pane, 0))
        self.assertFalse(prompt.ready(pane, 1))
        self.assertFalse(prompt.ready("1. Yes, proceed (y)", 2))
        self.assertFalse(prompt.ready(pane, 3))
        self.assertFalse(prompt.ready(pane, 4))
        self.assertTrue(prompt.ready(pane, 4.5))

    def test_title_can_arrive_before_or_after_the_interactive_request(self):
        for model in (None, HOST_MODEL):
            with self.subTest(model=model):
                fixture = TerminalExchange(check_shell=model is not None)
                tools = [{"name": "apply_patch"}, {"name": "exec_command"}]
                title = {"model": model, "tools": tools,
                         "input": [user_message("Generate a title for " + fixture.prompt)],
                         "text": {"format": {"type": "json_schema",
                                  "schema": {"properties": {"title": {"type": "string"}}}}}}
                response = fixture.respond(title)
                self.assertIn(b"Check NetBSD tools", response)
                self.assertNotIn(b"tool_call", response)
                self.assertNotIn(b"function_call", response)
                self.assertFalse(fixture.received)
                request = {"model": model, "tools": tools, "input": [user_message(fixture.prompt)]}
                self.assertIn(b"call_", fixture.respond(request))
                self.assertTrue(fixture.received)
                self.assertIn(b"Check NetBSD tools", fixture.respond(title))
                self.assertFalse(fixture.approved)

    def test_prompt_quoted_in_a_different_request_cannot_get_an_edit(self):
        fixture = TerminalExchange()
        for text in ("something else", "Summarize this: " + fixture.prompt):
            with self.assertRaisesRegex(ValueError, "terminal prompt"):
                fixture.respond({"input": [user_message(text)], "tools": [{"name": "apply_patch"}]})
            self.assertFalse(fixture.received)

    def test_ui_must_approve_an_edit_before_the_reply(self):
        fixture = TerminalExchange()
        request = {"input": [user_message(fixture.prompt)], "tools": [{"name": "apply_patch"}]}
        call = fixture.respond(request)
        self.assertIn(fixture.nonce.encode(), call)
        other = fixture.respond({"input": [{"type": "message"}], "tools": [{"name": "extra"}]})
        self.assertNotIn(fixture.answer.encode(), other)
        self.assertNotIn(b"apply_patch", other)
        output = {"input": [
            {"type": "custom_tool_call_output", "call_id": EDIT, "output": "M challenge.txt"},
        ]}
        with self.assertRaisesRegex(ValueError, "approved edit"):
            fixture.respond(output)
        fixture.approved = True
        self.assertIn(fixture.answer.encode(), fixture.respond(output))

    def test_shell_result_is_required_before_interactive_patch(self):
        fixture = TerminalExchange(check_shell=True)
        request = {"model": HOST_MODEL, "input": [user_message(fixture.prompt)],
                   "tools": [{"name": "shell_command"}, {"name": "apply_patch"}]}
        call = fixture.respond(request)
        self.assertIn(COMMAND.encode(), call)
        self.assertNotIn(fixture.nonce.encode(), call)
        result = {"type": "function_call_output", "call_id": CALL, "output": "wrong value"}
        with self.assertRaisesRegex(ValueError, "native command result"):
            fixture.respond({"input": [result]})
        result["output"] = "core-limit=0 NetBSD 11.1 amd64 " + fixture.nonce
        self.assertIn(b"apply_patch", fixture.respond({"input": [result]}))
        self.assertEqual(fixture.shell.calls, 2)

    def test_background_request_cannot_produce_a_patch_or_proof(self):
        fixture = TerminalExchange()
        response = fixture.respond({"input": [user_message(fixture.prompt)], "tools": []})
        self.assertNotIn(b"apply_patch", response)
        self.assertNotIn(fixture.answer.encode(), response)
        self.assertFalse(fixture.received)

    def test_unrelated_prompt_is_not_an_edit_request(self):
        fixture = TerminalExchange()
        with self.assertRaisesRegex(ValueError, "terminal prompt"):
            fixture.respond({"input": ["something else"], "tools": [{"name": "apply_patch"}]})
        self.assertFalse(fixture.received)
