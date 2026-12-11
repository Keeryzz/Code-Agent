
"""FastAPI 路由和请求验证测试。"""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from mini_agent.web.app import create_app


class TestWebApp(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.app = create_app(service=self.service)
        self.client = TestClient(self.app)

    def test_health_check(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "service": "code-agent",
            },
        )

    def test_chat_endpoint(self):
        self.service.chat.return_value = "你好"

        response = self.client.post(
            "/api/chat",
            json={
                "message": "你好",
                "allow_file_writes": False,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "你好")
        self.service.chat.assert_called_once_with(
            "你好",
            allow_file_writes=False,
        )

    def test_chat_rejects_empty_message(self):
        response = self.client.post(
            "/api/chat",
            json={"message": "   "},
        )

        self.assertEqual(response.status_code, 422)
        self.service.chat.assert_not_called()

    def test_chat_rejects_unknown_fields(self):
        response = self.client.post(
            "/api/chat",
            json={
                "message": "你好",
                "unexpected": True,
            },
        )

        self.assertEqual(response.status_code, 422)
        self.service.chat.assert_not_called()

    def test_create_task_endpoint(self):
        self.service.run_task.return_value = {
            "task_id": "a" * 32,
            "status": "completed",
            "report": "任务完成",
            "task": {
                "task_id": "a" * 32,
                "status": "completed",
            },
        }

        response = self.client.post(
            "/api/tasks",
            json={
                "task": "检查项目",
                "allow_file_writes": False,
                "max_replans": 1,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "completed")
        self.service.run_task.assert_called_once_with(
            "检查项目",
            allow_file_writes=False,
            max_replans=1,
        )

    def test_create_task_rejects_invalid_replan_count(self):
        response = self.client.post(
            "/api/tasks",
            json={
                "task": "检查项目",
                "max_replans": 10,
            },
        )

        self.assertEqual(response.status_code, 422)
        self.service.run_task.assert_not_called()

    def test_list_tasks_endpoint(self):
        self.service.list_tasks.return_value = [
            {"task_id": "a" * 32, "status": "completed"}
        ]

        response = self.client.get("/api/tasks")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["tasks"]), 1)
        self.service.list_tasks.assert_called_once_with()

    def test_get_task_endpoint(self):
        task = {
            "task_id": "a" * 32,
            "status": "completed",
            "steps": [],
        }
        self.service.get_task.return_value = task

        response = self.client.get(
            f"/api/tasks/{'a' * 32}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["task"], task)

    def test_resume_task_endpoint(self):
        self.service.resume_task.return_value = {
            "task_id": "b" * 32,
            "status": "completed",
            "report": "恢复完成",
            "task": {
                "task_id": "b" * 32,
                "status": "completed",
            },
        }

        response = self.client.post(
            f"/api/tasks/{'b' * 32}/resume",
            json={
                "allow_file_writes": True,
                "max_replans": 2,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.service.resume_task.assert_called_once_with(
            "b" * 32,
            allow_file_writes=True,
            max_replans=2,
        )

    def test_missing_task_returns_404(self):
        self.service.get_task.side_effect = FileNotFoundError(
            "任务不存在"
        )

        response = self.client.get(
            f"/api/tasks/{'c' * 32}"
        )

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
