import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mini_agent import evaluation as ev
from mini_agent.cli import main
from mini_agent.web.app import create_app


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        target = patch.object(ev, "REPORTS", self.root)
        target.start()
        self.addCleanup(target.stop)

    def test_offline_has_no_scores_or_network(self):
        with patch("mini_agent.llm.httpx.post") as post:
            report = ev.evaluate()
        post.assert_not_called()
        self.assertEqual(len(report["rows"]), 12)
        for group in report["summary"]:
            self.assertEqual(group["errors"], 0)
            self.assertIsNone(group["passed"])
            self.assertIsNone(group["rate"])
            self.assertEqual(group["tools"], 4)
        selected = {row["skill"] for row in report["rows"] if row["variant"] == "C"}
        self.assertEqual(selected, {"bug-fix","code-review","refactor","write-tests"})
        self.assertEqual(ev.recent()[0], report)

    def test_strict_grade(self):
        case = ev.CASES[2]
        for text in ('{"answer": "18"}', '{"answer": 18,"other":1}', '18', 'not json'):
            self.assertNotEqual(ev.grade(case, text, True), "通过")
        self.assertEqual(ev.grade(case, '{"answer":18}', False), "未读取文件")
        self.assertEqual(ev.grade(case, '{"answer":18}', True), "通过")

    def test_only_demo_read(self):
        tools = ev.FixtureTools(ev.CASES[0])
        for name in ["run_command", "write_file", "restore_file", "read_file"]:
            result = tools.execute_result({"function":{"name":name,"arguments":{"path":"agent.py"}}}, True)
            self.assertFalse(result.success)
        self.assertFalse(tools.read)

    @patch("mini_agent.evaluation.require_api_key")
    def test_live_data_flow_with_mock(self, key):
        def model(messages, tools):
            self.assertEqual([t["function"]["name"] for t in tools], ["read_file"])
            if len(messages) == 2:
                call = dict(id="x", function=dict(name="read_file",arguments='{"path":"demo.py"}'))
                return dict(message=dict(role="assistant",tool_calls=[call]),finish_reason="tool_calls",
                            usage=dict(prompt_tokens=100,completion_tokens=10,prompt_cache_hit_tokens=20))
            source = json.loads(messages[-1]["content"])["content"]
            answer = next(c.expected for c in ev.CASES if c.source == source)
            return dict(message=dict(role="assistant",content=json.dumps(dict(answer=answer))),
                        finish_reason="stop",usage=dict(prompt_tokens=300,completion_tokens=5,prompt_cache_hit_tokens=180))
        with patch("mini_agent.llm._call_llm",side_effect=model):
            report = ev.evaluate(True)
        for group in report["summary"]:
            self.assertEqual(group["passed"], 4)
            self.assertEqual(group["rate"], .5)
            self.assertEqual(group["input"], 1600)
            self.assertEqual(group["output"], 60)

    def test_offline_web_cannot_trigger_live(self):
        with TestClient(create_app()) as client, patch("mini_agent.llm.httpx.post") as post:
            report = client.post("/api/evaluations/preview", json={"live":True}).json()
            self.assertFalse(report["live"])
            self.assertEqual(client.get("/api/evaluations").json()["reports"], [report])
            post.assert_not_called()

    def test_cli_offline_and_repetitions(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["eval","--repeat","2"]), 0)
        rows = ev.recent()[0]["rows"]
        self.assertEqual(len(rows), 24)
        self.assertNotEqual(rows[0]["variant"], rows[12]["variant"])
        with self.assertRaises(ValueError):
            ev.evaluate(repeat=6)
