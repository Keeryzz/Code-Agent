
import json
import unittest
from unittest.mock import patch

from mini_agent.agent import Agent
from mini_agent.planner import Planner, MAX_PLAN_STEPS


VALID_PLAN = {
    "goal": "检查并修复项目问题",
    "steps": [
        {
            "description": "检查项目目录和相关代码",
            "expected_result": "确定需要检查的文件",
        },
        {
            "description": "运行测试并分析错误",
            "expected_result": "得到测试结果和错误原因",
        },
    ],
}


class TestPlanner(unittest.TestCase):

    @patch("mini_agent.planner.call_llm")
    def test_create_plan_parses_json(self, mock_call_llm):
        """
        测试：Planner 能够正常解析 JSON 计划。
        """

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
    def test_create_plan_accepts_json_code_fence(
        self,
        mock_call_llm,
    ):
        """
        测试：兼容 Markdown JSON 代码围栏。
        """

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
        """
        测试：拒绝空任务。
        """

        with self.assertRaises(ValueError):

            Planner().create_plan("   ")

    def test_rejects_too_many_steps(self):
        """
        测试：拒绝超过最大步骤数量的计划。
        """

        too_many = {
            "goal": "测试计划",
            "steps": [
                {
                    "description": f"步骤 {i}",
                    "expected_result": f"结果 {i}",
                }
                for i in range(MAX_PLAN_STEPS + 1)
            ],
        }

        with self.assertRaises(RuntimeError):

            Planner._validate_plan(too_many)

    def test_rejects_missing_expected_result(self):
        """
        测试：拒绝缺少预期结果的步骤。
        """

        bad_plan = {
            "goal": "测试计划",
            "steps": [
                {
                    "description": "检查文件",
                }
            ],
        }

        with self.assertRaises(RuntimeError):

            Planner._validate_plan(bad_plan)


class TestPlanExecution(unittest.TestCase):

    def test_executes_steps_in_order(self):
        """
        测试：Agent 能够按照计划顺序执行任务。
        """

        agent = Agent()

        with patch.object(
            agent.planner,
            "create_plan",
            return_value=VALID_PLAN,
        ):

            with patch.object(
                agent,
                "chat",
                side_effect=[
                    "已检查文件",
                    "测试完成",
                ],
            ) as mock_chat:

                report = agent.plan_and_execute(
                    "检查并修复项目",
                    allow_file_writes=False,
                )

        self.assertEqual(
            mock_chat.call_count,
            2,
        )

        self.assertIn(
            "Agent 已完成 2/2",
            report,
        )

        self.assertIn(
            "检查项目目录和相关代码",
            mock_chat.call_args_list[0].args[0],
        )

        self.assertFalse(
            mock_chat.call_args_list[0].kwargs[
                "allow_file_writes"
            ]
        )

    def test_stops_after_step_error(self):
        """
        测试：某一步执行失败后，停止后续任务。
        """

        agent = Agent()

        with patch.object(
            agent.planner,
            "create_plan",
            return_value=VALID_PLAN,
        ):

            with patch.object(
                agent,
                "chat",
                side_effect=[
                    RuntimeError("mock failure"),
                ],
            ) as mock_chat:

                report = agent.plan_and_execute(
                    "检查项目"
                )

        self.assertEqual(
            mock_chat.call_count,
            1,
        )

        self.assertIn(
            "[失败] 第 1/2 步",
            report,
        )

        self.assertIn(
            "Agent 已完成 0/2",
            report,
        )


if __name__ == "__main__":
    unittest.main()
