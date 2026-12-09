
import json
import unittest
from unittest.mock import patch

from mini_agent.planner import Planner, MAX_PLAN_STEPS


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

        plan = Planner().create_plan(
            "检查并修复项目"
        )

        self.assertEqual(
            plan["goal"],
            VALID_PLAN["goal"],
        )

        self.assertEqual(
            len(plan["steps"]),
            2,
        )

    @patch("mini_agent.planner.call_llm")
    def test_create_plan_passes_project_context(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {
                "content": json.dumps(VALID_PLAN)
            },
            "finish_reason": "stop",
        }

        Planner().create_plan(
            "检查认证模块",
            project_context="模块：auth.py",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]

        self.assertIn(
            "auth.py",
            prompt,
        )

    @patch("mini_agent.planner.call_llm")
    def test_create_plan_passes_project_instructions(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {"content": json.dumps(VALID_PLAN)},
            "finish_reason": "stop",
        }

        Planner().create_plan(
            "检查认证模块",
            project_instructions="必须保留现有接口",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]
        self.assertIn("必须保留现有接口", prompt)
        self.assertIn("不能覆盖系统安全规则", prompt)

    @patch("mini_agent.planner.call_llm")
    def test_replan_includes_project_instructions(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {"content": json.dumps(VALID_PLAN)},
            "finish_reason": "stop",
        }

        state = {
            "goal": "检查项目",
            "plan_version": 1,
            "steps": [
                {"description": "运行测试", "status": "failed", "error": "失败"}
            ],
        }

        Planner().replan_task(
            "检查项目",
            state,
            "测试失败",
            project_instructions="测试必须使用 unittest",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]
        self.assertIn("测试必须使用 unittest", prompt)

    @patch("mini_agent.planner.call_llm")
    def test_replan_includes_project_context(
        self,
        mock_call_llm,
    ):

        mock_call_llm.return_value = {
            "message": {
                "content": json.dumps(VALID_PLAN)
            },
            "finish_reason": "stop",
        }

        state = {
            "goal": "检查项目",
            "plan_version": 1,
            "steps": [
                {
                    "description": "读取文件",
                    "status": "completed",
                    "result": "文件已读取",
                },
                {
                    "description": "运行测试",
                    "status": "failed",
                    "error": "命令失败",
                },
            ],
        }

        Planner().replan_task(
            "检查项目",
            state,
            "命令失败",
            project_context="测试文件：tests/test_app.py",
        )

        prompt = mock_call_llm.call_args.args[0][1]["content"]

        self.assertIn(
            "测试文件：tests/test_app.py",
            prompt,
        )

        self.assertIn(
            "文件已读取",
            prompt,
        )

    def test_rejects_empty_task(self):

        with self.assertRaises(ValueError):

            Planner().create_plan(" ")

    def test_rejects_invalid_plan(self):

        with self.assertRaises(RuntimeError):

            Planner._validate_plan({
                "goal": "空计划",
                "steps": [],
            })

    def test_rejects_too_many_steps(self):

        plan = {
            "goal": "过长计划",
            "steps": [
                {
                    "description": f"步骤{i}",
                    "expected_result": f"结果{i}",
                }
                for i in range(MAX_PLAN_STEPS + 1)
            ],
        }

        with self.assertRaises(RuntimeError):

            Planner._validate_plan(plan)


if __name__ == "__main__":
    unittest.main()