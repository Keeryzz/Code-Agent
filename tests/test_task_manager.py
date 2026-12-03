
import unittest

from mini_agent.task_manager import TaskManager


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
        self.manager = TaskManager()

    def test_create_task_initializes_pending_steps(self):
        """
        创建任务后，所有步骤都应该处于 pending 状态。
        """

        state = self.manager.create_task(SAMPLE_PLAN)

        self.assertEqual(
            state["status"],
            "planned",
        )

        self.assertEqual(
            state["total_steps"],
            2,
        )

        self.assertEqual(
            state["completed_steps"],
            0,
        )

        self.assertEqual(
            state["current_step"],
            None,
        )

        for step in state["steps"]:
            self.assertEqual(
                step["status"],
                "pending",
            )

    def test_completes_steps_and_updates_task_status(self):
        """
        完成所有步骤后，整个任务应该标记为 completed。
        """

        self.manager.create_task(SAMPLE_PLAN)

        # 启动第一步
        self.manager.start_step(1)

        state = self.manager.get_state()

        self.assertEqual(
            state["status"],
            "running",
        )

        self.assertEqual(
            state["current_step"],
            1,
        )

        # 完成第一步
        self.manager.complete_step(
            1,
            "项目目录检查完成",
        )

        state = self.manager.get_state()

        self.assertEqual(
            state["completed_steps"],
            1,
        )

        self.assertEqual(
            state["status"],
            "running",
        )

        # 启动并完成第二步
        self.manager.start_step(2)

        self.manager.complete_step(
            2,
            "测试完成",
        )

        state = self.manager.get_state()

        self.assertEqual(
            state["status"],
            "completed",
        )

        self.assertEqual(
            state["completed_steps"],
            2,
        )

        self.assertEqual(
            state["current_step"],
            None,
        )

    def test_failed_step_marks_task_as_failed(self):
        """
        步骤失败后，整个任务应该标记为 failed。
        """

        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        self.manager.fail_step(
            1,
            "测试执行异常",
        )

        state = self.manager.get_state()

        self.assertEqual(
            state["status"],
            "failed",
        )

        self.assertEqual(
            state["failed_steps"],
            1,
        )

        self.assertEqual(
            state["steps"][0]["status"],
            "failed",
        )

        self.assertEqual(
            state["steps"][0]["error"],
            "测试执行异常",
        )

        self.assertEqual(
            state["steps"][1]["status"],
            "pending",
        )

    def test_cannot_start_another_step_while_one_is_running(self):
        """
        当前步骤还没有结束时，不能启动另一个步骤。
        """

        self.manager.create_task(SAMPLE_PLAN)

        self.manager.start_step(1)

        with self.assertRaises(RuntimeError):
            self.manager.start_step(2)

    def test_cannot_complete_a_pending_step(self):
        """
        未启动的步骤不能直接标记为完成。
        """

        self.manager.create_task(SAMPLE_PLAN)

        with self.assertRaises(RuntimeError):

            self.manager.complete_step(
                1,
                "完成",
            )

    def test_rejects_invalid_plan(self):
        """
        缺少有效步骤的计划不能创建任务。
        """

        invalid_plan = {
            "goal": "测试",
            "steps": [],
        }

        with self.assertRaises(ValueError):
            self.manager.create_task(invalid_plan)

    def test_get_state_returns_independent_copy(self):
        """
        修改外部获取到的状态，不应该影响内部状态。
        """

        self.manager.create_task(SAMPLE_PLAN)

        state = self.manager.get_state()

        state["status"] = "failed"

        internal_state = self.manager.get_state()

        self.assertEqual(
            internal_state["status"],
            "planned",
        )


if __name__ == "__main__":
    unittest.main()
