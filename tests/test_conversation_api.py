"""普通对话持久化、统一历史和 API 的集成测试。"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from mini_agent.web.app import create_app
from mini_agent.web.service import AgentService


class StatefulAgent:
    def __init__(self):
        self.messages = [{"role": "system", "content": "测试 system prompt"}]
        self.received_contexts = []

    def chat(self, message, allow_file_writes=False):
        self.received_contexts.append(list(self.messages))
        self.messages.append({"role": "user", "content": message})
        answer = f"回答：{message}"
        self.messages.append({"role": "assistant", "content": answer})
        return answer


class ConversationAPITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        config = SimpleNamespace(tasks_dir=Path(self.temp_dir.name))
        self.agent = StatefulAgent()
        self.service = AgentService(config=config, agent=self.agent)
        self.client = TestClient(create_app(service=self.service))

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("mini_agent.web.service.require_api_key")
    def test_chat_creates_and_continues_conversation(self, _mock_key):
        first = self.client.post("/api/chat", json={"message": "分析登录模块"})
        self.assertEqual(first.status_code, 200)
        first_data = first.json()
        conversation_id = first_data["conversation_id"]
        self.assertTrue(conversation_id.startswith("chat-"))
        self.assertEqual(first_data["title"], "分析登录模块")

        second = self.client.post("/api/chat", json={
            "message": "继续分析认证流程", "conversation_id": conversation_id,
        })
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["conversation_id"], conversation_id)
        self.assertEqual(
            [message["role"] for message in self.agent.received_contexts[1]],
            ["system", "user", "assistant"],
        )
        self.assertEqual(
            self.agent.messages,
            [{"role": "system", "content": "测试 system prompt"}],
        )

        detail = self.client.get(f"/api/conversations/{conversation_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            [message["role"] for message in detail.json()["conversation"]["messages"]],
            ["user", "assistant", "user", "assistant"],
        )

    @patch("mini_agent.web.service.require_api_key")
    def test_failed_chat_keeps_user_message(self, _mock_key):
        def fail_chat(message, allow_file_writes=False):
            raise RuntimeError("模型请求失败")

        self.agent.chat = fail_chat
        response = self.client.post("/api/chat", json={"message": "保存我的问题"})
        self.assertEqual(response.status_code, 409)
        history = self.client.get("/api/conversations")
        self.assertEqual(len(history.json()["conversations"]), 1)
        conversation_id = history.json()["conversations"][0]["id"]
        detail = self.client.get(f"/api/conversations/{conversation_id}")
        messages = detail.json()["conversation"]["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "user")

    @patch("mini_agent.web.service.require_api_key")
    def test_task_is_included_in_unified_history(self, _mock_key):
        task_id = "a" * 32
        self.service._ensure_runtime()
        self.service._storage.save({
            "task_id": task_id,
            "goal": "检查任务模块",
            "user_request": "检查任务模块",
            "status": "completed",
            "steps": [{"number": 1, "result": "检查完成"}],
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        })
        chat = self.service._conversation_storage.create("解释 API")
        response = self.client.get("/api/conversations")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["type"] for item in response.json()["conversations"]},
            {"chat", "task"},
        )
        task_detail = self.client.get(f"/api/conversations/{task_id}")
        self.assertEqual(
            task_detail.json()["conversation"]["title"],
            "检查任务模块",
        )
        self.assertEqual(
            task_detail.json()["conversation"]["messages"][0]["role"],
            "user",
        )

        deleted = self.client.delete(f"/api/conversations/{chat['conversation_id']}")
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json()["deleted"])

    def test_legacy_task_detail_gets_compatible_title_and_messages(self):
        task_id = "b" * 32
        self.service._ensure_runtime()
        self.service._storage.save({
            "task_id": task_id,
            "goal": "修复旧任务",
            "user_request": "修复旧任务",
            "status": "completed",
            "steps": [],
        })
        detail = self.service.get_conversation(task_id)
        self.assertEqual(detail["title"], "修复旧任务")
        self.assertEqual(detail["messages"][0]["content"], "修复旧任务")


if __name__ == "__main__":
    unittest.main()