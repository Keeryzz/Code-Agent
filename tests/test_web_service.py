
"""AgentService 的单元测试。"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mini_agent.task_storage import TaskStorage
from mini_agent.web.service import AgentService


class TestAgentService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config = SimpleNamespace(
            tasks_dir=Path(self.temp_dir.name),
        )
        self.agent = Mock()
        self.service = AgentService(
            config=self.config,
            agent=self.agent,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("mini_agent.web.service.require_api_key")
    def test_chat_delegates_to_agent(self, mock_require_key):
        self.agent.chat.return_value = "回答内容"

        result = self.service.chat(
            "你好",
            allow_file_writes=False,
        )

        self.assertEqual(result, "回答内容")
        self.agent.chat.assert_called_once_with(
            "你好",
            allow_file_writes=False,
        )
        mock_require_key.assert_called_once_with()

    @patch("mini_agent.web.service.require_api_key")
    def test_run_task_returns_persisted_agent_state(self, mock_require_key):
        state = {
            "task_id": "a" * 32,
            "status": "completed",
            "steps": [],
        }
        self.agent.plan_and_execute.return_value = "任务报告"
        self.agent.get_task_state.return_value = state

        result = self.service.run_task(
            "检查项目",
            allow_file_writes=True,
            max_replans=1,
        )

        self.assertEqual(result["task_id"], "a" * 32)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["report"], "任务报告")
        self.assertEqual(result["task"], state)

        self.agent.plan_and_execute.assert_called_once_with(
            "检查项目",
            allow_file_writes=True,
            max_replans=1,
        )
        mock_require_key.assert_called_once_with()

    @patch("mini_agent.web.service.require_api_key")
    def test_resume_task_delegates_to_agent(self, mock_require_key):
        state = {
            "task_id": "b" * 32,
            "status": "completed",
            "steps": [],
        }
        self.agent.resume_task.return_value = "恢复报告"
        self.agent.get_task_state.return_value = state

        result = self.service.resume_task(
            "b" * 32,
            allow_file_writes=False,
            max_replans=2,
        )

        self.assertEqual(result["report"], "恢复报告")
        self.assertEqual(result["task_id"], "b" * 32)
        self.agent.resume_task.assert_called_once_with(
            "b" * 32,
            allow_file_writes=False,
            max_replans=2,
        )
        mock_require_key.assert_called_once_with()

    def test_list_tasks_does_not_require_model(self):
        self.agent.list_tasks.return_value = [
            {"task_id": "a" * 32, "status": "completed"}
        ]

        with patch("mini_agent.web.service.require_api_key") as mock_key:
            result = self.service.list_tasks()

        self.assertEqual(len(result), 1)
        self.agent.list_tasks.assert_called_once_with()
        mock_key.assert_not_called()

    def test_get_task_reads_from_task_storage(self):
        storage = TaskStorage(self.temp_dir.name)
        task = {
            "task_id": "c" * 32,
            "status": "completed",
            "steps": [],
        }
        storage.save(task)

        result = self.service.get_task("c" * 32)

        self.assertEqual(result, task)

    @patch("mini_agent.web.service.require_api_key")
    def test_run_task_rejects_missing_agent_state(self, mock_require_key):
        self.agent.plan_and_execute.return_value = "报告"
        self.agent.get_task_state.return_value = None

        with self.assertRaisesRegex(
            RuntimeError,
            "没有返回有效的任务状态",
        ):
            self.service.run_task("检查项目")

    def test_service_serializes_agent_operations(self):
        self.assertTrue(hasattr(self.service._lock, "acquire"))
        self.assertTrue(hasattr(self.service._lock, "release"))


if __name__ == "__main__":
    unittest.main()
