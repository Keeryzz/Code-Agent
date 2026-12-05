
import tempfile
import unittest
from pathlib import Path

from mini_agent.codebase_context import CodebaseContext
from mini_agent.code_search import CodeSearch
from mini_agent.project_analyzer import ProjectAnalyzer


class TestCodebaseContext(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "src" / "sample").mkdir(parents=True)

        (
            self.root / "src" / "sample" / "auth.py"
        ).write_text(
            "class AuthService:\n"
            "    def login(self, username):\n"
            "        return validate_user(username)\n\n"
            "def validate_user(username):\n"
            "    return bool(username)\n",
            encoding="utf-8",
        )

        analyzer = ProjectAnalyzer(self.root)
        searcher = CodeSearch(self.root)

        self.builder = CodebaseContext(
            analyzer,
            searcher,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_build_context_includes_project_structure_and_search_hits(self):

        context = self.builder.build_context(
            "AuthService login",
            max_chars=5000,
        )

        self.assertIn(
            "项目代码上下文",
            context,
        )

        self.assertIn(
            "src/sample/auth.py",
            context,
        )

        self.assertIn(
            "AuthService",
            context,
        )

    def test_context_has_maximum_character_limit(self):

        context = self.builder.build_context(
            "no matching terms",
            max_chars=1000,
        )

        self.assertLessEqual(
            len(context),
            1020,
        )

    def test_rejects_empty_query(self):

        with self.assertRaises(ValueError):

            self.builder.build_context(" ")

    def test_rejects_invalid_context_limit(self):

        with self.assertRaises(ValueError):

            self.builder.build_context(
                "auth",
                max_chars=100,
            )

    def test_accepts_long_task_description(self):
        """
        回归测试：
        即使传入超过 200 字符的任务描述，
        也不应该因为 CodeSearch 的关键词长度限制而失败。
        """

        long_query = (
            "请分析当前项目结构，并检查相关模块的实现和调用关系。"
            + "请结合文件内容、类结构、函数定义和模块之间的关系进行分析。"
            * 15
            + "重点关注 AuthService、login 和 validate_user。"
        )

        self.assertGreater(
            len(long_query),
            200,
        )

        context = self.builder.build_context(
            long_query,
            max_chars=10000,
            max_results=8,
        )

        self.assertIn(
            "项目代码上下文",
            context,
        )

        self.assertIn(
            "AuthService",
            context,
        )

        self.assertIn(
            "src/sample/auth.py",
            context,
        )

    def test_identifier_extraction_limits_search_terms(self):

        long_query = (
            "Agent Planner TaskManager "
            "ProjectAnalyzer CodeSearch CodebaseContext "
            "AuthService login validate_user extra_function"
        )

        from mini_agent.codebase_context import (
            CodebaseContext as Context,
        )

        terms = Context._identifier_terms(long_query)

        self.assertLessEqual(len(terms), 8)

        self.assertIn(
            "Agent",
            terms,
        )


if __name__ == "__main__":
    unittest.main()
