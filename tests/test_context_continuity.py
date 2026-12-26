import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mini_agent import tools
from mini_agent.agent import Agent
from mini_agent.llm import call_llm
from mini_agent.message_validator import validate_messages
from mini_agent.runtime import Run, running
from mini_agent.tool_result import ToolResult
from mini_agent.usage import Snapshot
from mini_agent.web.service import AgentService
from mini_agent.web.tool_history import remember, restore


def call(key="a", name="read_file", **args):
    return dict(id=key, type="function", function=dict(
        name=name, arguments=json.dumps(args or {"path": "demo.py"})))


def batch(*calls):
    return dict(role="assistant", content=None, tool_calls=list(calls))


def answer(message):
    return dict(message=message, finish_reason="tool_calls" if message.get("tool_calls") else "stop")


def output(key="a", content="sample"):
    return dict(role="tool", tool_call_id=key, content=ToolResult(True, content).for_model())


USER = dict(role="user", content="请读取文件")
DONE = dict(role="assistant", content="已读取")


class TestContextContinuity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "demo.py"
        self.file.write_text("private-source")
        self.config = SimpleNamespace(tasks_dir=self.root / "tasks")
        for mocked in (patch.object(tools, "WORKSPACE_ROOT", self.root),
                       patch("mini_agent.web.service.require_api_key")):
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_reject_bad_sequence_before_http(self):
        for invalid in (
            [USER, batch(call())],
            [USER, output()],
            [USER, batch(call()), output("b")],
            [USER, batch(call()), output(), output()],
            [USER, batch(call(), call()), output()],
            [USER, batch(call()), DONE, output()],
            [dict(role="unknown", content="x")],
            [dict(role="user", content=123)],
            [dict(role="assistant", tool_calls="invalid")],
        ):
            with self.subTest(invalid=invalid), patch("mini_agent.llm.httpx.post") as post:
                with self.assertRaises(ValueError):
                    call_llm(invalid)
                post.assert_not_called()
        validate_messages([USER, batch(call(), call("b")), output("b"), output(), DONE])

    def test_invalid_batch_never_executes_first_write(self):
        agent = Agent()
        first = call("a", "write_file", path="demo.py", content="overwrite", overwrite=True)
        with patch("mini_agent.agent.call_llm", return_value=answer(batch(first, call()))), \
                patch.object(agent.tool_registry, "execute_result") as execute:
            with self.assertRaises(ValueError):
                agent.chat("修改", allow_file_writes=True)
            execute.assert_not_called()
        self.assertEqual(len(agent.messages), 1)

    def test_snapshot_and_permission_refresh(self):
        agent = Agent()
        with patch.object(agent, "load_project_instructions", side_effect=["first", "second"]) as load, \
                patch("mini_agent.agent.call_llm", side_effect=[
                    answer(batch(call())), answer(DONE), answer(DONE)]) as model:
            agent.chat("读取")
            agent.chat("后续", allow_file_writes=True)
        self.assertEqual(load.call_count, 2)
        requests = model.call_args_list
        self.assertEqual(requests[0].args[0][0], requests[1].args[0][0])
        self.assertIn("second", requests[2].args[0][0]["content"])
        self.assertNotEqual(requests[1].kwargs["tools"], requests[2].kwargs["tools"])

    def test_web_prefix_restart_and_invalidation(self):
        service = AgentService(self.config)
        snapshots = []
        def model(messages, tools=None):
            snapshots.append(messages)
            return answer(batch(call()) if len(snapshots) == 1 else DONE)
        with patch("mini_agent.llm._call_llm", side_effect=model):
            with running(Run("chat", directory=self.root)):
                key = service.chat_conversation("分析文件")["conversation_id"]
            public = service.get_conversation(key)
            self.assertNotIn("tool_history", public)
            self.assertEqual(len(public["messages"]), 2)
            raw = service._conversation_storage.load(key)
            self.assertNotIn("private-source", json.dumps(raw))
            with running(Run("chat", directory=self.root)) as run:
                service.chat_conversation("继续", key)
            metrics = [json.loads(line)["metrics"] for line in
                       (self.root / (run.id + ".jsonl")).read_text().splitlines()
                       if '"metrics"' in line][0]
            self.assertEqual(metrics["prefix"]["kind"], "append")
            self.assertEqual(metrics["prefix"]["shared"], 4)
            prior = Snapshot.capture(snapshots[1], [])
            old = Snapshot.capture([snapshots[1][0], snapshots[1][1], DONE, snapshots[2][-1]], [])
            self.assertEqual(old.compare(prior)["shared"], 2)
            service = AgentService(self.config)
            service.chat_conversation("再次读取", key)
            self.assertEqual(snapshots[3][:4], snapshots[1])
            self.file.write_text("new-content")
            service.chat_conversation("变化了吗", key)
            self.assertIn("历史结果已失效", snapshots[4][3]["content"])
            self.assertNotIn("private-source", str(snapshots[4]))
            self.assertNotIn("new-content", str(snapshots[4]))
            service.chat_conversation("新会话")
            self.assertEqual(len(snapshots[5]), 2)

    def test_large_or_writable_results_are_only_summarized(self):
        for fn in [call(), call("a", "write_file", path="a", content="secret-args"),
                   call("a", "run_command", command="secret-args")]:
            groups = remember([USER, batch(fn), output(content="private" * 1000), DONE])
            self.assertNotIn("secret-args", str(groups))
            self.assertNotIn("private", str(groups))
            restored = restore(dict(messages=[USER, DONE], tool_history={"1": groups}), 5)
            self.assertIn("历史工具摘要", restored[-1]["content"])
            validate_messages(restored)

    def test_history_never_replays_write(self):
        groups = remember([USER, batch(call()), output(), DONE])
        groups[0]["refs"][0]["name"] = "write_file"
        with patch.object(tools, "write_file") as write:
            restored = restore(dict(messages=[USER, DONE], tool_history={"1": groups}), 5)
            self.assertEqual(restored, [USER, DONE])
            write.assert_not_called()

    def test_complete_batches_or_no_batch(self):
        groups = remember([USER, batch(call(), call("b")), output(), output("b"), DONE])
        record = dict(messages=[USER, DONE], tool_history={"1": groups})
        validate_messages(restore(record, 5))
        with patch("mini_agent.web.tool_history.MAX_HISTORY_CHARS", 5):
            self.assertEqual(restore(record, 5), [USER, DONE])

    def test_failed_turn_stays_visible_only(self):
        failed = dict(role="user", content="已取消的写入请求")
        record = dict(messages=[USER, DONE, failed])
        self.assertEqual(restore(record, 5), [USER, DONE])
        self.assertEqual(record["messages"][-1], failed)

    def test_web_api_continuity(self):
        from fastapi.testclient import TestClient
        from mini_agent.web.app import create_app
        service = AgentService(self.config)
        with TestClient(create_app(service)) as client, patch(
            "mini_agent.llm._call_llm",
            side_effect=[answer(batch(call())), answer(DONE), answer(DONE)]
        ) as model:
            first = client.post("/api/chat", json={"message": "查看文件"})
            key = first.json()["conversation_id"]
            second = client.post("/api/chat", json={"message": "继续", "conversation_id": key})
            self.assertEqual(second.status_code, 200)
            sent = model.call_args_list[2].args[0]
            self.assertEqual([m["role"] for m in sent],
                             ["system", "user", "assistant", "tool", "assistant", "user"])
            self.assertIn("private-source", sent[3]["content"])
            visible = client.get("/api/conversations/" + key)
            self.assertNotIn("private-source", visible.text)
            self.assertNotIn("tool_history", visible.text)
