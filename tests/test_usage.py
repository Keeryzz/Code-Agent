import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch, Mock

from mini_agent.llm import call_llm
from mini_agent.runtime import Run, running
from mini_agent.usage import Meter, normalize_usage


class UsageTests(unittest.TestCase):
    def test_weighted_rate_and_missing(self):
        meter = Meter()
        first = meter.record([], [], dict(prompt_tokens=100, completion_tokens=5,
                                          prompt_cache_hit_tokens=20, prompt_cache_miss_tokens=80))
        second = meter.record([], [], dict(prompt_tokens=900, completion_tokens=15,
                                           prompt_tokens_details={"cached_tokens": 810}))
        last = meter.record([], [], None)["summary"]
        self.assertEqual(first["summary"]["rate"], .2)
        self.assertEqual(second["summary"]["rate"], .83)
        self.assertEqual(last["sums"]["total"], 1020)
        self.assertEqual(last["coverage"]["hit"], 2)
        self.assertEqual(last["calls"], 3)
        self.assertEqual(last["rate"], .83)

    def test_empty_and_zero_are_distinct(self):
        self.assertIsNone(normalize_usage({})["hit"])
        self.assertIsNone(normalize_usage({"prompt_tokens": True})["input"])
        self.assertIsNone(normalize_usage({"prompt_cache_hit_tokens": -1})["hit"])
        self.assertIsNone(normalize_usage({"prompt_tokens": 1, "prompt_cache_hit_tokens": 2})["hit"])
        meter = Meter()
        zero = meter.record([], None, dict(prompt_tokens=0, prompt_cache_hit_tokens=0))
        self.assertIsNone(zero["summary"]["rate"])
        missed = meter.record([], None, dict(prompt_tokens=30, prompt_cache_hit_tokens=0))
        self.assertEqual(missed["summary"]["rate"], 0)

    def test_prefix_snapshots_and_isolation(self):
        meter = Meter()
        messages = [dict(role="system", content="<PROJECT_INSTRUCTIONS>x</PROJECT_INSTRUCTIONS>")]
        self.assertEqual(meter.record(messages, None, {})["prefix"]["kind"], "first")
        messages.append(dict(role="user", content="hello"))
        appended = meter.record(messages, [], {})["prefix"]
        self.assertEqual((appended["kind"], appended["shared"]), ("append", 1))
        messages[0]["content"] = messages[0]["content"].replace("x", "y")
        changed = meter.record(messages, [{"name": "read"}], {})["prefix"]
        self.assertEqual(changed["shared"], 0)
        self.assertTrue(changed["system"] and changed["instructions"] and changed["tools"])
        self.assertEqual(meter.record(messages[:1], None, {})["prefix"]["kind"], "shorter")
        self.assertIsNone(Meter().previous)

    @patch("mini_agent.llm.API_KEY", "dummy")
    @patch("mini_agent.llm.httpx.post")
    def test_retries_count_once_no_content_logged(self, post):
        import httpx
        raw = dict(prompt_tokens=30, completion_tokens=2, prompt_cache_hit_tokens=12, extra="hidden-meta")
        response = Mock()
        response.json.return_value = dict(usage=raw, choices=[dict(
            message=dict(role="assistant", content="hidden-answer"), finish_reason="stop")])
        post.side_effect = [httpx.ConnectError("mock"), response]
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch("mini_agent.llm.time.sleep"), \
                patch.dict("os.environ", CODE_AGENT_CONTEXT_DEBUG="1"), redirect_stderr(err):
            run = Run("chat", directory=Path(tmp))
            with running(run):
                result = call_llm([dict(role="user", content="hidden-body")])
            text = (Path(tmp) / (run.id + ".jsonl")).read_text()
        self.assertEqual(result["usage"], raw)
        self.assertNotIn("hidden-", text + err.getvalue())
        stats = [json.loads(line)["metrics"] for line in text.splitlines() if '"metrics"' in line]
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["summary"]["rate"], .4)
        self.assertIn("Prefix Debug", err.getvalue())
