
import tempfile
import unittest

from mini_agent.task_manager import TaskManager
from mini_agent.task_storage import TaskStorage


SAMPLE_PLAN = {
    "goal": "检查并修复项目问题",
    "steps": [
        {
            "description": "检查项目目录",
            "expected_result": "确定项目结构",
        },
        {
            "description": "运行代码测试",
            "expected_result": "得到测试结果",
        },
    ],
}


class TestTaskManager(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.manager = TaskManager(
            TaskStorage(self.temp_directory.name)
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_create_task_initializes_pending_steps(self):
        state = self.manager.create_task(SAMPLE_PLAN)

        self.assertEqual(state["status"], "planned")
        self.assertEqual(state["total_steps"], 2)
        self.assertEqual(state["completed_steps"], 0)

        for step in state["steps"]:
            self.assertEqual(step["status"], "pending")

    def test_completes_steps_and_updates_task_status(self):
        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        self.manager.complete_step(
            1,
            "目录检查完成",
        )

        state = self.manager.get_state()

        self.assertEqual(state["status"], "running")
        self.assertEqual(state["completed_steps"], 1)

        self.manager.start_step(2)

        self.manager.complete_step(
            2,
            "测试完成",
        )

        state = self.manager.get_state()

        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["completed_steps"], 2)

    def test_failed_step_marks_task_as_failed(self):
        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        self.manager.fail_step(
            1,
            "测试异常",
        )

        state = self.manager.get_state()

        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["failed_steps"], 1)
        self.assertEqual(state["steps"][0]["status"], "failed")

    def test_cannot_start_another_step_while_one_is_running(self):
        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        with self.assertRaises(RuntimeError):
            self.manager.start_step(2)

    def test_cannot_complete_a_pending_step(self):
        self.manager.create_task(SAMPLE_PLAN)

        with self.assertRaises(RuntimeError):
            self.manager.complete_step(
                1,
                "不应直接完成",
            )

    def test_rejects_invalid_plan(self):
        with self.assertRaises(ValueError):
            self.manager.create_task({
                "goal": "无步骤任务",
                "steps": [],
            })

    def test_get_state_returns_independent_copy(self):
        self.manager.create_task(SAMPLE_PLAN)

        state = self.manager.get_state()
        state["status"] = "failed"

        self.assertEqual(
            self.manager.get_state()["status"],
            "planned",
        )

    def test_state_is_persisted_and_can_be_loaded(self):
        created = self.manager.create_task(
            SAMPLE_PLAN,
            "检查项目",
        )

        task_id = created["task_id"]

        self.manager.start_step(1)

        self.manager.complete_step(
            1,
            "已检查",
        )

        another = TaskManager(self.manager.storage)

        loaded = another.load_task(task_id)

        self.assertEqual(
            loaded["steps"][0]["status"],
            "completed",
        )

        self.assertEqual(
            loaded["completed_steps"],
            1,
        )

    def test_interrupted_step_can_be_prepared_for_resume(self):
        created = self.manager.create_task(SAMPLE_PLAN)

        task_id = created["task_id"]

        self.manager.start_step(1)

        another = TaskManager(self.manager.storage)

        loaded = another.load_task(task_id)

        self.assertEqual(
            loaded["status"],
            "interrupted",
        )

        self.assertEqual(
            loaded["steps"][0]["status"],
            "interrupted",
        )

        resumed = another.prepare_resume()

        self.assertEqual(
            resumed["steps"][0]["status"],
            "pending",
        )

        self.assertTrue(
            resumed["steps"][0]["resume_check_required"]
        )

    def test_replan_preserves_completed_steps(self):
        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        self.manager.complete_step(
            1,
            "目录检查完成",
        )

        self.manager.start_step(2)

        self.manager.fail_step(
            2,
            "测试命令失败",
        )

        new_plan = {
            "goal": "检查并修复项目问题",
            "steps": [
                {
                    "description": "检查测试配置",
                    "expected_result": "确认测试入口",
                }
            ],
        }

        state = self.manager.apply_replan(
            new_plan,
            "原测试命令失败",
        )

        self.assertEqual(state["plan_version"], 2)

        self.assertEqual(
            state["steps"][0]["status"],
            "completed",
        )

        self.assertEqual(
            state["steps"][1]["status"],
            "pending",
        )

        self.assertEqual(state["total_steps"], 2)


if __name__ == "__main__":
    unittest.main()
