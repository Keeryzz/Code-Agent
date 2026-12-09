import tempfile
import unittest
from pathlib import Path

from mini_agent.project_instructions import (
    ProjectInstructions,
    MAX_INSTRUCTION_FILE_BYTES,
    MAX_TOTAL_INSTRUCTION_CHARS,
)


class TestProjectInstructions(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_loads_root_and_nested_instruction_files(self):
        (self.root / "AGENTS.md").write_text(
            "项目根规则：使用 Python",
            encoding="utf-8",
        )
        nested = self.root / "src" / "api"
        nested.mkdir(parents=True)
        (nested / "AGENTS.md").write_text(
            "API 规则：保留现有接口",
            encoding="utf-8",
        )

        content = ProjectInstructions(self.root).load()

        self.assertIn("AGENTS.md", content)
        self.assertIn("项目根规则：使用 Python", content)
        self.assertIn("src/api/AGENTS.md", content)
        self.assertIn("API 规则：保留现有接口", content)

    def test_returns_clear_message_when_no_instruction_exists(self):
        content = ProjectInstructions(self.root).load()
        self.assertIn("未发现 AGENTS.md", content)

    def test_skips_ignored_directories(self):
        ignored = self.root / ".venv"
        ignored.mkdir()
        (ignored / "AGENTS.md").write_text(
            "不应该被加载",
            encoding="utf-8",
        )

        content = ProjectInstructions(self.root).load()
        self.assertNotIn("不应该被加载", content)

    def test_does_not_read_oversized_instruction_file(self):
        (self.root / "AGENTS.md").write_text(
            "x" * (MAX_INSTRUCTION_FILE_BYTES + 1),
            encoding="utf-8",
        )

        content = ProjectInstructions(self.root).load()
        self.assertIn("未读取", content)
        self.assertLessEqual(len(content), MAX_TOTAL_INSTRUCTION_CHARS)

    def test_rejects_non_directory_root(self):
        file_path = self.root / "not-a-directory"
        file_path.write_text("x", encoding="utf-8")

        with self.assertRaises(ValueError):
            ProjectInstructions(file_path)

    def test_skips_symlinked_instruction_file(self):
        external = self.root.parent / "outside-AGENTS.md"
        external.write_text("外部指令", encoding="utf-8")
        link = self.root / "AGENTS.md"
        try:
            link.symlink_to(external)
        except OSError:
            self.skipTest("当前环境不支持创建符号链接")

        content = ProjectInstructions(self.root).load()
        self.assertNotIn("外部指令", content)


if __name__ == "__main__":
    unittest.main()
