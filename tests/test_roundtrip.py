# SPDX-License-Identifier: Apache-2.0
"""The loopback fixture must check the actual tool output before it can pass."""

import json
import unittest

from roundtrip import ANSWER, CALL, COMMAND, Exchange


class ExchangeTests(unittest.TestCase):
    def test_command_and_reply(self):
        for name in ("shell_command", "exec_command"):
            fixture = Exchange("nonce")
            request = fixture.respond({"tools": [{"name": name}]})
            self.assertIn(COMMAND.encode(), request)
            response = fixture.respond({"input": [
                {"type": "function_call_output", "call_id": CALL,
                 "output": "NetBSD 11.1 amd64\nnonce"},
            ]})
            self.assertIn(ANSWER.encode(), response)
            self.assertEqual(fixture.calls, 2)

    def test_reject_wrong_system_or_stale_file(self):
        for output in ("Linux x86_64 nonce", "NetBSD 11.1 amd64 old"):
            fixture = Exchange("nonce")
            fixture.respond({"tools": [{"name": "exec_command"}]})
            with self.assertRaisesRegex(ValueError, "unexpected native command result"):
                fixture.respond({"input": [
                    {"type": "function_call_output", "call_id": CALL, "output": output},
                ]})
            self.assertEqual(fixture.calls, 1)
