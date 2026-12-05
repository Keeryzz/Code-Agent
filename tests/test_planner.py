
import json
import tempfile
import unittest
from unittest.mock import patch

from mini_agent.agent import Agent
from mini_agent.planner import Planner
from mini_agent.task_storage import TaskStorage


VALID_PLAN = {
    "goal": "检查并修复项目问题",
    "steps": [
        {
            "description": "检查项目目录",
            "expected_result": "确定需要检查的文件",
        },
        {
            "description": "运行项目测试",
            "expected_result": "得到测试结果",
        },
    ],
}


class TestPlanner(unittest.TestCase):

    @patch("mini_agent.planner.call_llm")
    def test_create_plan_parses_json(self, mock_call_llm):

        mock_call_llm.return_value = {
            "message": {
                "content": json.dumps(VALID_PLAN)
            },
            "finish_reason": "stop",
        }

        plan = Planner().create_plan("检查并修复项目")

        self.assertEqual(
            plan["goal"],
            VALID_PLAN["goal"],
        )

        self.assertEqual(
            len(plan["steps"]),
            2,
        )

    @patch("mini_agent.planner.call_llm")
    def test_create_plan_accepts_json_code_fence(self, mock_call_llm):

        mock_call_llm.return_value = {
            "message": {
                "content": (
                    "```json\n"
                    + json.dumps(VALID_PLAN)
                    + "\n```"
                )
            },
            "finish_reason": "stop",
        }

        plan = Planner().create_plan("检查项目")

        self.assertEqual(
            len(plan["steps"]),
            2,
        )

    def test_rejects_empty_task(self):

        with self.assertRaises(ValueError):
            Planner().create_plan("   ")

    def test_rejects_invalid_plan(self):

        with self.assertRaises(RuntimeError):
            Planner._validate_plan({
                "goal": "无步骤",
                "steps": [],
            })

    @patch("mini_agent.planner.call_llm")
    def test_replan_prompt_includes_completed_work_and_failure(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {
                "content": json.dumps({
                    "goal": "完成检查",
                    "steps": [
                        {
                            "description": "检查替代测试入口",
                            "expected_result": "确认可用测试方式",
                        }
                    ],
                })
            },
            "finish_reason": "stop",
        }

        state = {
            "goal": "完成检查",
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
                    "error": "命令不可用",
                },
            ],
        }

        plan = Planner().replan_task(
            "完成检查",
            state,
            "命令不可用",
        )

        self.assertEqual(
            plan["steps"][0]["description"],
            "检查替代测试入口",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]

        self.assertIn("目录已检查", prompt)
        self.assertIn("命令不可用", prompt)


class TestAgentPlanExecution(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.agent = Agent(
            TaskStorage(self.temp_directory.name)
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_executes_steps_in_order(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=VALID_PLAN,
            ),
            patch.object(
                self.agent,
                "chat",
                side_effect=["目录已检查", "测试完成"],
            ) as mock_chat,
        ):

            report = self.agent.plan_and_execute(
                "检查并修复项目"
            )

        self.assertEqual(mock_chat.call_count, 2)

        self.assertIn(
            "Agent 已完成 2/2 个步骤",
            report,
        )

        self.assertEqual(
            self.agent.get_task_state()["status"],
            "completed",
        )

    def test_replans_when_a_step_raises(self):

        replacement_plan = {
            "goal": VALID_PLAN["goal"],
            "steps": [
                {
                    "description": "检查测试配置",
                    "expected_result": "确定正确的测试命令",
                }
            ],
        }

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=VALID_PLAN,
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
                    RuntimeError("测试命令失败"),
                    "替代测试已完成",
                ],
            ),
        ):

            report = self.agent.plan_and_execute(
                "检查项目"
            )

        self.assertEqual(mock_replan.call_count, 1)

        self.assertEqual(
            self.agent.get_task_state()["plan_version"],
            2,
        )

        self.assertEqual(
            self.agent.get_task_state()["status"],
            "completed",
        )

        self.assertIn("计划版本：2", report)

    def test_stops_when_replanning_fails(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=VALID_PLAN,
            ),
            patch.object(
                self.agent.planner,
                "replan_task",
                side_effect=RuntimeError("Planner 服务不可用"),
            ),
            patch.object(
                self.agent,
                "chat",
                side_effect=RuntimeError("步骤执行失败"),
            ),
        ):

            report = self.agent.plan_and_execute("检查项目")

        self.assertEqual(
            self.agent.get_task_state()["status"],
            "failed",
        )

        self.assertIn("Planner 服务不可用", report)

    def test_resume_loaded_interrupted_task(self):

        created = self.agent.task_manager.create_task(
            VALID_PLAN,
            user_request="检查项目",
        )

        task_id = created["task_id"]

        self.agent.task_manager.start_step(1)

        restarted = Agent(
            TaskStorage(self.temp_directory.name)
        )

        with patch.object(
            restarted,
            "chat",
            side_effect=[
                "核验后确认第一步已完成",
                "测试完成",
            ],
        ) as mock_chat:

            report = restarted.resume_task(
                task_id,
                allow_file_writes=False,
            )

        first_prompt = mock_chat.call_args_list[0].args[0]

        self.assertIn(
            "先读取并检查当前项目文件和实际状态",
            first_prompt,
        )

        self.assertFalse(
            mock_chat.call_args_list[0].kwargs["allow_file_writes"]
        )

        self.assertEqual(
            restarted.get_task_state()["status"],
            "completed",
        )

        self.assertIn("任务状态：已完成", report)


if __name__ == "__main__":
    unittest.main()
