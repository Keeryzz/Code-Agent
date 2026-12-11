
import unittest

from fastapi.testclient import TestClient

from mini_agent.web.app import create_app


class FakeAgentService:
    """用于前端与 API 路由测试的模拟服务。"""

    def chat(self, message, allow_file_writes=False):
        return f"收到消息：{message}"

    def run_task(
        self,
        task,
        allow_file_writes=False,
        max_replans=2,
    ):
        return {
            "task_id": "test-task-001",
            "status": "completed",
            "report": f"任务已完成：{task}",
            "task": {
                "task_id": "test-task-001",
                "user_request": task,
                "status": "completed",
                "steps": [],
            },
        }

    def resume_task(
        self,
        task_id,
        allow_file_writes=False,
        max_replans=2,
    ):
        return {
            "task_id": task_id,
            "status": "completed",
            "report": "恢复完成",
            "task": {
                "task_id": task_id,
                "status": "completed",
                "steps": [],
            },
        }

    def list_tasks(self):
        return [
            {
                "task_id": "test-task-001",
                "user_request": "测试任务",
                "status": "completed",
            }
        ]

    def get_task(self, task_id):
        if task_id != "test-task-001":
            raise FileNotFoundError("任务不存在")

        return {
            "task_id": task_id,
            "user_request": "测试任务",
            "status": "completed",
            "report": "测试报告",
            "steps": [],
        }


class TestWebFrontend(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(
            create_app(service=FakeAgentService())
        )

    def test_homepage_returns_html(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("Code Agent", response.text)

    def test_stylesheet_is_accessible(self):
        response = self.client.get("/static/styles.css")

        self.assertEqual(response.status_code, 200)
        self.assertIn(".app-shell", response.text)

    def test_javascript_is_accessible(self):
        response = self.client.get("/static/app.js")

        self.assertEqual(response.status_code, 200)
        self.assertIn("function initialize", response.text)

    def test_health_api_still_works(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "service": "code-agent",
            },
        )

    def test_chat_api_still_works(self):
        response = self.client.post(
            "/api/chat",
            json={
                "message": "你好",
                "allow_file_writes": False,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["response"],
            "收到消息：你好",
        )

    def test_task_api_still_works(self):
        response = self.client.post(
            "/api/tasks",
            json={
                "task": "检查项目",
                "allow_file_writes": False,
                "max_replans": 1,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["task_id"],
            "test-task-001",
        )
        self.assertEqual(response.json()["status"], "completed")

    def test_task_history_api_still_works(self):
        response = self.client.get("/api/tasks")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["tasks"]), 1)

    def test_task_detail_api_still_works(self):
        response = self.client.get("/api/tasks/test-task-001")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["task"]["task_id"],
            "test-task-001",
        )

    def test_resume_api_still_works(self):
        response = self.client.post(
            "/api/tasks/test-task-001/resume",
            json={
                "allow_file_writes": False,
                "max_replans": 1,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "completed")


if __name__ == "__main__":
    unittest.main()
