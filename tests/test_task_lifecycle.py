
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from mini_agent.agent import Agent
from mini_agent.planner import Planner
from mini_agent.task_manager import TaskManager
from mini_agent.task_storage import TaskStorage


PLAN = {
    "goal": "完成项目检查和测试",
    "steps": [
        {
            "description": "检查项目结构",
            "expected_result": "了解项目目录和主要模块",
        },
        {
            "description": "运行项目测试",
            "expected_result": "获得测试结果",
        },
    ],
}


class TaskStorageTests(unittest.TestCase):

    def test_save_load_and_list_tasks(self):

        with tempfile.TemporaryDirectory() as directory:

            storage = TaskStorage(directory)
            task_id = uuid.uuid4().hex

            data = {
                "task_id": task_id,
                "goal": "测试持久化",
                "status": "planned",
                "updated_at": "2026-12-05T10:00:00+00:00",
            }

            storage.save(data)

            self.assertEqual(storage.load(task_id), data)
            self.assertEqual(len(storage.list_tasks()), 1)

    def test_rejects_unsafe_task_id(self):

        with tempfile.TemporaryDirectory() as directory:

            storage = TaskStorage(directory)

            with self.assertRaises(ValueError):
                storage.load("../../outside")

    def test_list_tasks_skips_corrupt_json(self):

        with tempfile.TemporaryDirectory() as directory:

            storage = TaskStorage(directory)

            corrupt_file = Path(directory) / f"{uuid.uuid4().hex}.json"

            corrupt_file.write_text(
                "{broken json",
                encoding="utf-8",
            )

            self.assertEqual(
                storage.list_tasks(),
                [],
            )


class TaskManagerPersistenceTests(unittest.TestCase):

    def setUp(self):

        self.temp_directory = tempfile.TemporaryDirectory()

        self.storage = TaskStorage(
            self.temp_directory.name
        )

        self.manager = TaskManager(
            storage=self.storage
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_state_is_saved_after_each_transition(self):

        state = self.manager.create_task(
            PLAN,
            user_request="检查项目",
        )

        task_id = state["task_id"]

        self.manager.start_step(1)

        self.manager.complete_step(
            1,
            "项目结构已检查",
        )

        loaded = self.storage.load(task_id)

        self.assertEqual(
            loaded["steps"][0]["status"],
            "completed",
        )

        self.assertEqual(
            loaded["completed_steps"],
            1,
        )

    def test_running_task_is_marked_interrupted_after_reload(self):

        created = self.manager.create_task(
            PLAN,
            user_request="检查项目",
        )

        task_id = created["task_id"]

        self.manager.start_step(1)

        new_manager = TaskManager(
            storage=self.storage
        )

        loaded = new_manager.load_task(task_id)

        self.assertEqual(
            loaded["status"],
            "interrupted",
        )

        self.assertEqual(
            loaded["steps"][0]["status"],
            "interrupted",
        )

        self.assertTrue(
            loaded["steps"][0]["resume_check_required"]
        )

    def test_prepare_resume_resets_interrupted_step_to_pending(self):

        created = self.manager.create_task(
            PLAN,
            user_request="检查项目",
        )

        task_id = created["task_id"]

        self.manager.start_step(1)

        new_manager = TaskManager(
            storage=self.storage
        )

        new_manager.load_task(task_id)

        resumed = new_manager.prepare_resume()

        self.assertEqual(
            resumed["status"],
            "planned",
        )

        self.assertEqual(
            resumed["steps"][0]["status"],
            "pending",
        )

        self.assertTrue(
            resumed["steps"][0]["resume_check_required"]
        )

    def test_replan_preserves_completed_steps_and_replaces_remaining(self):

        self.manager.create_task(
            PLAN,
            user_request="检查项目",
        )

        self.manager.start_step(1)

        self.manager.complete_step(
            1,
            "已检查项目结构",
        )

        self.manager.start_step(2)

        self.manager.fail_step(
            2,
            "测试命令执行异常",
        )

        new_plan = {
            "goal": "完成项目检查和替代验证",
            "steps": [
                {
                    "description": "检查测试配置",
                    "expected_result": "确认测试入口",
                },
                {
                    "description": "重新运行适用测试",
                    "expected_result": "得到测试结果",
                },
            ],
        }

        updated = self.manager.apply_replan(
            new_plan,
            reason="原测试步骤执行失败",
        )

        self.assertEqual(
            updated["plan_version"],
            2,
        )

        self.assertEqual(
            updated["status"],
            "planned",
        )

        self.assertEqual(
            updated["steps"][0]["status"],
            "completed",
        )

        self.assertEqual(
            updated["steps"][0]["result"],
            "已检查项目结构",
        )

        self.assertEqual(
            updated["steps"][1]["description"],
            "检查测试配置",
        )

        self.assertEqual(
            updated["steps"][1]["status"],
            "pending",
        )

        self.assertEqual(
            updated["total_steps"],
            3,
        )

        self.assertEqual(
            len(updated["replan_history"]),
            1,
        )


class PlannerReplanningTests(unittest.TestCase):

    @patch("mini_agent.planner.call_llm")
    def test_replan_prompt_contains_completed_work_and_failure(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {
                "content": (
                    '{"goal":"完成项目检查",'
                    '"steps":[{"description":"检查测试配置",'
                    '"expected_result":"确认测试入口"}]}'
                )
            },
            "finish_reason": "stop",
        }

        state = {
            "goal": "完成项目检查",
            "plan_version": 1,
            "steps": [
                {
                    "description": "检查目录",
                    "status": "completed",
                    "result": "目录已检查",
                    "error": None,
                },
                {
                    "description": "运行测试",
                    "status": "failed",
                    "error": "测试命令不存在",
                },
            ],
        }

        plan = Planner().replan_task(
            user_request="检查项目",
            current_task_state=state,
            failure_reason="测试命令不存在",
        )

        self.assertEqual(
            plan["steps"][0]["description"],
            "检查测试配置",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]

        self.assertIn("目录已检查", prompt)
        self.assertIn("测试命令不存在", prompt)


class AgentTaskLifecycleTests(unittest.TestCase):

    def setUp(self):

        self.temp_directory = tempfile.TemporaryDirectory()

        self.storage = TaskStorage(
            self.temp_directory.name
        )

        self.agent = Agent(
            task_storage=self.storage
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_plan_and_execute_persists_completed_task(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ),
            patch.object(
                self.agent,
                "chat",
                side_effect=[
                    "目录已检查",
                    "测试已运行",
                ],
            ),
        ):

            report = self.agent.plan_and_execute(
                "检查项目"
            )

        state = self.agent.get_task_state()

        persisted = self.storage.load(
            state["task_id"]
        )

        self.assertEqual(
            state["status"],
            "completed",
        )

        self.assertEqual(
            state["completed_steps"],
            2,
        )

        self.assertEqual(
            persisted["status"],
            "completed",
        )

        self.assertIn("任务 ID：", report)

        self.assertIn(
            "Agent 已完成 2/2 个步骤",
            report,
        )

    def test_dynamic_replanning_after_step_error(self):

        replacement_plan = {
            "goal": PLAN["goal"],
            "steps": [
                {
                    "description": "检查测试配置并选择测试入口",
                    "expected_result": "确定可用测试命令",
                }
            ],
        }

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ),
            patch.object(
                self.agent.planner,
                "replan_task",
                return_value=replacement_plan,
            ) as mock_replan,
            patch.object(
                self.agent,
                "chat",
                side_effect=[
                    "目录已检查",
                    RuntimeError("测试命令执行失败"),
                    "新测试步骤已完成",
                ],
            ) as mock_chat,
        ):

            report = self.agent.plan_and_execute(
                "检查并测试项目"
            )

        state = self.agent.get_task_state()

        self.assertEqual(
            mock_replan.call_count,
            1,
        )

        self.assertEqual(
            mock_chat.call_count,
            3,
        )

        self.assertEqual(
            state["plan_version"],
            2,
        )

        self.assertEqual(
            state["status"],
            "completed",
        )

        self.assertEqual(
            state["steps"][0]["status"],
            "completed",
        )

        self.assertEqual(
            state["steps"][1]["description"],
            "检查测试配置并选择测试入口",
        )

        self.assertIn("计划版本：2", report)

    def test_resume_interrupted_task_rechecks_before_continuing(self):

        created = self.agent.task_manager.create_task(
            PLAN,
            user_request="检查项目",
        )

        task_id = created["task_id"]

        self.agent.task_manager.start_step(1)

        # 模拟程序重启：创建新的 Agent，
        # 但仍然使用同一个任务存储目录。
        restarted_agent = Agent(
            task_storage=self.storage
        )

        with patch.object(
            restarted_agent,
            "chat",
            side_effect=[
                "检查发现第一步已经完成",
                "测试已运行",
            ],
        ) as mock_chat:

            report = restarted_agent.resume_task(
                task_id,
                allow_file_writes=False,
            )

        first_prompt = mock_chat.call_args_list[0].args[0]

        self.assertIn(
            "先读取并检查当前项目文件和实际状态",
            first_prompt,
        )

        self.assertFalse(
            mock_chat.call_args_list[0].kwargs[
                "allow_file_writes"
            ]
        )

        self.assertEqual(
            restarted_agent.get_task_state()["status"],
            "completed",
        )

        self.assertIn(
            "任务状态：已完成",
            report,
        )

    def test_replan_failure_keeps_task_failed_and_records_reason(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ),
            patch.object(
                self.agent.planner,
                "replan_task",
                side_effect=RuntimeError("Planner API 不可用"),
            ),
            patch.object(
                self.agent,
                "chat",
                side_effect=[
                    RuntimeError("步骤执行失败")
                ],
            ),
        ):

            report = self.agent.plan_and_execute(
                "检查项目"
            )

        state = self.agent.get_task_state()

        self.assertEqual(
            state["status"],
            "failed",
        )

        self.assertTrue(
            state["replan_history"][-1]["replan_failed"]
        )

        self.assertIn(
            "Planner API 不可用",
            report,
        )


if __name__ == "__main__":
    unittest.main()
