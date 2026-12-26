import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from mini_agent.agent import Agent
from mini_agent.context_manager import Budget, BudgetExceeded, prepare
from mini_agent.message_validator import validate_messages
from mini_agent.tool_result import ToolResult
from mini_agent.web.app import create_app
from mini_agent.web.service import AgentService

SYSTEM = {"role":"system", "content":"系统权限只读"}
ASK = {"role":"user", "content":"继续"}
OLD = [{"role":"user", "content":"禁止改动公开接口"}, {"role":"assistant","content":"旧内容"*2500}]
CALL = {"id":"r1","type":"function","function":{"name":"list_files","arguments":"{}"}}


def reply(text):
    return dict(message=dict(role="assistant",content=text),finish_reason="stop")


class ContextManagerTests(unittest.TestCase):
    def test_short_input_unchanged(self):
        msgs = [SYSTEM, ASK]
        result, stats = prepare(msgs, [], Budget())
        self.assertEqual(result, msgs)
        self.assertEqual(stats["saved"], 0)

    def test_automatic_summary_preserves_rules(self):
        result, stats = prepare([SYSTEM, *OLD, ASK], [], Budget(5000, 500))
        self.assertEqual(stats["folded"], 1)
        self.assertIn("禁止改动公开接口", result[-1]["content"])
        self.assertTrue(result[-1]["content"].endswith("继续"))
        self.assertEqual(result[0], SYSTEM)
        self.assertGreater(stats["saved"], 0)
        self.assertLessEqual(stats["used"], 4500)
        self.assertEqual(ASK["content"], "继续")

    def test_truncated_output_remains_paired(self):
        tool = ToolResult(False, "报错" * 8000, "failure", 1)
        msgs = [SYSTEM, ASK, dict(role="assistant",tool_calls=[CALL]),
                dict(role="tool",tool_call_id="r1",content=tool.for_model())]
        result, stats = prepare(msgs, [], Budget(4096, 512))
        validate_messages(result)
        self.assertIn("truncated", json.loads(result[-1]["content"]))
        self.assertEqual(json.loads(result[-1]["content"])["exit_code"], 1)
        self.assertGreater(stats["saved"], 10000)

    def test_current_request_overflow(self):
        with self.assertRaises(BudgetExceeded):
            prepare([SYSTEM, dict(role="user",content="长"*5000)], [], Budget(2000,400))
        with self.assertRaises(ValueError):
            Budget(100, 101)

    def test_cli_manual(self):
        agent = Agent()
        agent.messages.extend([*OLD, ASK, reply("ok")["message"]])
        self.assertEqual(agent.compact(), 1)
        with patch("mini_agent.agent.call_llm",return_value=reply("ok")) as model:
            agent.chat("继续")
        self.assertIn("<history>", model.call_args.args[0][1]["content"])
        self.assertEqual(agent.messages[2], OLD[1])

    def test_model_receives_progress(self):
        agent = Agent()
        tool = dict(message=dict(role="assistant", tool_calls=[CALL]), finish_reason="tool_calls")
        with patch("mini_agent.agent.call_llm",side_effect=[tool,reply("OK")]) as model:
            agent.chat("看看文件")
        data = json.loads(model.call_args.args[0][-1]["content"])
        self.assertEqual(data["agent_status"]["tools"], 1)
        self.assertEqual(data["agent_status"]["remaining"], 19)
        self.assertFalse(data["agent_status"]["writes"])

    def test_web_manual_survives_reload(self):
        with tempfile.TemporaryDirectory() as tmp, patch("mini_agent.web.service.require_api_key"), \
                patch("mini_agent.agent.call_llm",side_effect=[reply("长"*3500),reply("ok"),reply("继续"),reply("new")]) as model:
            config = SimpleNamespace(tasks_dir=Path(tmp))
            with TestClient(create_app(AgentService(config))) as api:
                key = api.post("/api/chat",json={"message":"不要删测试"}).json()["conversation_id"]
                api.post("/api/chat",json={"conversation_id":key,"message":"第二轮"})
                path = "/api/conversations/" + key
                orig = api.get(path).json()["conversation"]["messages"]
                info = api.post(path+"/compact").json()
                self.assertEqual(info["turns"],1)
                self.assertLess(info["after"],info["before"])
                self.assertEqual(api.get(path).json()["conversation"]["messages"], orig)
                self.assertEqual(model.call_count,2)
            with TestClient(create_app(AgentService(config))) as api:
                api.post("/api/chat",json={"conversation_id":key,"message":"继续"})
                self.assertIn("<history>",model.call_args.args[0][1]["content"])
                api.post("/api/chat",json={"message":"新会话"})
                self.assertEqual(len(model.call_args.args[0]),2)

    def test_budget_limits_payload_and_fails_before_http(self):
        from mini_agent.llm import call_llm
        with patch.dict("os.environ", CODE_AGENT_CONTEXT_WINDOW="3000", CODE_AGENT_OUTPUT_RESERVE="450"), \
                patch("mini_agent.llm.API_KEY", "test"), patch("mini_agent.llm.httpx.post") as post:
            post.return_value.json.return_value = {"choices": [reply("ok")]}
            call_llm([SYSTEM, ASK])
            self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 450)
            with self.assertRaises(BudgetExceeded):
                call_llm([SYSTEM, dict(role="user", content="长"*4000)])
            self.assertEqual(post.call_count, 1)

    def test_tool_slimming_before_summary(self):
        tool = ToolResult(True, "文"*5800)
        messages = [SYSTEM, ASK, dict(role="assistant",tool_calls=[CALL]),
                    dict(role="tool",tool_call_id="r1",content=tool.for_model()),
                    reply("ok")["message"], ASK]
        result, stats = prepare(messages, [], Budget(9000, 1000))
        self.assertEqual(stats["folded"], 0)
        self.assertGreater(stats["saved"], 0)
        validate_messages(result)
