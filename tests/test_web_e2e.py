
"""Web 前端静态资源与任务 API 的端到端集成测试。

测试使用内存中的 FakeAgentService，不调用真实模型 API，也不修改项目文件。
"""

import unittest

from fastapi.testclient import TestClient

from mini_agent.web.app import create_app


class StatefulFakeAgentService:
    """模拟有状态的业务服务，覆盖完整的 HTTP 任务生命周期。"""

    def __init__(self):
        self.tasks = {}
        self.last_write_permission = None

    def chat(self, message, allow_file_writes=False):
        self.last_write_permission = allow_file_writes
        return f"Agent 回复：{message}"

    def run_task(
        self,
        task,
        allow_file_writes=False,
        max_replans=2,
    ):
        self.last_write_permission = allow_file_writes
        task_id = "a" * 32
        state = {
            "task_id": task_id,
            "user_request": task,
            "status": "interrupted",
            "steps": [
                {"description": "分析项目", "status": "completed"},
                {"description": "等待后续执行", "status": "pending"},
            ],
            "report": "任务已创建",
        }
        self.tasks[task_id] = state
        return {
            "task_id": task_id,
            "status": state["status"],
            "report": state["report"],
            "task": state,
        }

    def list_tasks(self):
        return list(self.tasks.values())

    def get_task(self, task_id):
        if task_id not in self.tasks:
            raise FileNotFoundError("任务不存在")
        return self.tasks[task_id]

    def resume_task(
        self,
        task_id,
        allow_file_writes=False,
        max_replans=2,
    ):
        self.last_write_permission = allow_file_writes
        state = self.get_task(task_id)
        state["status"] = "completed"
        state["report"] = "任务恢复完成"
        for step in state["steps"]:
            step["status"] = "completed"
        return {
            "task_id": task_id,
            "status": state["status"],
            "report": state["report"],
            "task": state,
        }


class TestWebEndToEnd(unittest.TestCase):
    def setUp(self):
        self.service = StatefulFakeAgentService()
        self.client = TestClient(create_app(service=self.service))

    def test_web_task_lifecycle(self):
        # 1. 浏览器能够加载首页和静态资源。
        homepage = self.client.get("/")
        self.assertEqual(homepage.status_code, 200)
        self.assertIn("Code Agent", homepage.text)
        self.assertGreater(len(homepage.content), 0)
        self.assertEqual(
            self.client.get("/static/styles.css").status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/static/app.js").status_code,
            200,
        )

        # 2. 健康检查与普通对话可用，写入权限默认关闭。
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)

        chat = self.client.post(
            "/api/chat",
            json={"message": "你好"},
        )
        self.assertEqual(chat.status_code, 200)
        self.assertEqual(chat.json()["response"], "Agent 回复：你好")
        self.assertFalse(self.service.last_write_permission)

        # 3. 创建任务后，可以从历史列表和详情接口读取。
        created = self.client.post(
            "/api/tasks",
            json={"task": "检查项目"},
        )
        self.assertEqual(created.status_code, 200)
        task_id = created.json()["task_id"]
        self.assertEqual(created.json()["status"], "interrupted")
        self.assertFalse(self.service.last_write_permission)

        history = self.client.get("/api/tasks")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()["tasks"]), 1)

        detail = self.client.get(f"/api/tasks/{task_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            detail.json()["task"]["user_request"],
            "检查项目",
        )

        # 4. 恢复任务后，状态更新为 completed。
        resumed = self.client.post(
            f"/api/tasks/{task_id}/resume",
            json={},
        )
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.json()["status"], "completed")
        self.assertEqual(
            self.client.get(f"/api/tasks/{task_id}").json()["task"]["status"],
            "completed",
        )
        self.assertFalse(self.service.last_write_permission)


if __name__ == "__main__":
    unittest.main()
