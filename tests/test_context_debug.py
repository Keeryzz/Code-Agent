import io
import os
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from unittest.mock import patch

from mini_agent.context_debug import debug_context


class TestContextDebug(unittest.TestCase):
    def report(self, messages, tools=None, enabled="1"):
        output = io.StringIO()
        with patch.dict(os.environ, {"CODE_AGENT_CONTEXT_DEBUG": enabled}), redirect_stderr(output):
            debug_context(messages, tools)
        return output.getvalue()

    def test_disabled(self):
        self.assertEqual(self.report([{"role": "user", "content": "hi"}], enabled=""), "")

    def test_counts_and_redaction(self):
        messages = [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": None, "tool_calls": [{"a": "secret"}]},
            {"role": "tool", "content": "你好"},
        ]
        before = deepcopy(messages)
        report = self.report(messages, [{"b": "private"}])
        self.assertEqual(messages, before)
        self.assertIn("重复正文 [0] -> [2]", report)
        self.assertIn("user=2 assistant=16 tool=2 tools=17 total=37", report)
        for value in ("你好", "secret", "private"):
            self.assertNotIn(value, report)

    def test_embedded_instructions(self):
        system = {"role": "system", "content": "<PROJECT_INSTRUCTIONS>规则</PROJECT_INSTRUCTIONS>"}
        self.assertNotIn("重复", self.report([system]))
        report = self.report([system, {"role": "user", "content": "步骤：规则。"}])
        self.assertIn("重复项目指令 [0] -> [1]", report)
        self.assertNotIn("规则", report)
