
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mini_agent.agent import Agent
from mini_agent.task_storage import TaskStorage
from mini_agent.project_analyzer import ProjectAnalyzer
from mini_agent.code_search import CodeSearch
from mini_agent.codebase_context import CodebaseContext


PLAN = {
    "goal": "检查项目代码",
    "steps": [
        {
            "description": "检查认证模块",
            "expected_result": "确定认证模块的主要实现",
        }
    ],
}


class TestAgentProjectContext(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "src" / "sample").mkdir(parents=True)

        (
            self.root / "src" / "sample" / "auth.py"
        ).write_text(
            "class AuthService:\n"
            "    def login(self):\n"
            "        return True\n",
            encoding="utf-8",
        )

        self.storage_dir = self.root / "task_data"

        self.agent = Agent(
            task_storage=TaskStorage(
                self.storage_dir
            )
        )

        # 为测试 Agent 注入临时项目目录，
        # 不扫描真实 Code Agent 项目。
        analyzer = ProjectAnalyzer(self.root)
        searcher = CodeSearch(self.root)

        self.agent.project_analyzer = analyzer
        self.agent.code_search = searcher

        self.agent.codebase_context = CodebaseContext(
            analyzer,
            searcher,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_agent_can_analyze_project(self):

        summary = self.agent.analyze_project()

        self.assertEqual(
            summary["python_files"],
            1,
        )

        self.assertTrue(
            any(
                item["name"] == "AuthService"
                for module in summary["modules"]
                for item in module["classes"]
            )
        )

    def test_agent_can_search_code_and_symbols(self):

        hits = self.agent.search_code("login")

        symbols = self.agent.search_symbols(
            "AuthService"
        )

        self.assertTrue(hits)
        self.assertTrue(symbols)

        self.assertEqual(
            symbols[0]["kind"],
            "class",
        )

    def test_plan_and_execute_uses_project_context(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ) as mock_plan,

            patch.object(
                self.agent,
                "chat",
                return_value="认证模块检查完成",
            ),
        ):

            self.agent.plan_and_execute(
                "检查认证模块"
            )

        context = mock_plan.call_args.kwargs[
            "project_context"
        ]

        self.assertIn(
            "AuthService",
            context,
        )

    def test_plan_and_execute_passes_project_instructions(self):

        (self.root / "AGENTS.md").write_text(
            "项目要求：不要修改公开接口",
            encoding="utf-8",
        )

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ) as mock_plan,
            patch.object(
                self.agent,
                "chat",
                return_value="检查完成",
            ),
        ):
            self.agent.plan_and_execute("检查认证模块")

        instructions = mock_plan.call_args.kwargs["project_instructions"]
        self.assertIn("不要修改公开接口", instructions)

    def test_task_instructions_only_in_system_message(self):
        marker = "规则仅注入一次"
        (self.root / "AGENTS.md").write_text(marker, encoding="utf-8")
        reply = {"message": {"role": "assistant", "content": "完成"},
                 "finish_reason": "stop"}
        with (
            patch.object(self.agent.planner, "create_plan", return_value=PLAN),
            patch("mini_agent.agent.call_llm", return_value=reply) as model,
        ):
            self.agent.plan_and_execute("检查认证模块")

        messages = model.call_args.args[0]
        self.assertIn(marker, messages[0]["content"])
        self.assertEqual(sum(m["content"].count(marker) for m in messages), 1)

    def test_chat_system_context_contains_project_instructions(self):

        (self.root / "AGENTS.md").write_text(
            "项目规则：运行单元测试",
            encoding="utf-8",
        )

        messages = self.agent._build_context_messages()
        system_content = messages[0]["content"]

        self.assertIn("项目规则：运行单元测试", system_content)
        self.assertIn("不能覆盖系统规则", system_content)

    def test_step_prompt_contains_relevant_project_context(self):

        with (
            patch.object(
                self.agent.planner,
                "create_plan",
                return_value=PLAN,
            ),

            patch.object(
                self.agent,
                "chat",
                return_value="完成",
            ) as mock_chat,
        ):

            self.agent.plan_and_execute(
                "检查认证模块"
            )

        prompt = mock_chat.call_args.args[0]

        self.assertIn(
            "AuthService",
            prompt,
        )

        self.assertIn(
            "src/sample/auth.py",
            prompt,
        )


if __name__ == "__main__":
    unittest.main()
