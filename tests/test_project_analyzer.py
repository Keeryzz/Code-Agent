
import tempfile
import unittest
from pathlib import Path

from mini_agent.project_analyzer import ProjectAnalyzer


class TestProjectAnalyzer(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "src" / "sample").mkdir(parents=True)

        (self.root / "src" / "sample" / "__init__.py").write_text(
            "",
            encoding="utf-8",
        )

        (self.root / "src" / "sample" / "service.py").write_text(
            "import json\n"
            "from pathlib import Path\n\n"
            "class Service:\n"
            "    def run(self):\n"
            "        return helper()\n\n"
            "def helper():\n"
            "    return json.dumps({'ok': True})\n",
            encoding="utf-8",
        )

        (self.root / "README.md").write_text(
            "sample project",
            encoding="utf-8",
        )

        (self.root / "broken.py").write_text(
            "def broken(:\n",
            encoding="utf-8",
        )

        (self.root / ".env").write_text(
            "SECRET=do-not-read",
            encoding="utf-8",
        )

        (self.root / ".env.local").write_text(
            "TOKEN=do-not-read",
            encoding="utf-8",
        )

        (self.root / ".git").mkdir()

        (self.root / ".git" / "secret.py").write_text(
            "password = 'x'",
            encoding="utf-8",
        )

        (self.root / ".venv").mkdir()

        (self.root / ".venv" / "fake.py").write_text(
            "class Hidden: pass",
            encoding="utf-8",
        )

        self.analyzer = ProjectAnalyzer(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_discovers_files_and_python_modules(self):

        result = self.analyzer.analyze()

        self.assertIn(
            "README.md",
            result["files"],
        )

        self.assertEqual(
            result["python_files"],
            3,
        )

        self.assertTrue(
            any(
                item["path"] == "src/sample/service.py"
                for item in result["modules"]
            )
        )

    def test_extracts_classes_functions_imports_and_methods(self):

        result = self.analyzer.analyze()

        module = next(
            item
            for item in result["modules"]
            if item["path"] == "src/sample/service.py"
        )

        self.assertIn(
            "json",
            module["imports"],
        )

        self.assertEqual(
            module["classes"][0]["name"],
            "Service",
        )

        self.assertEqual(
            module["classes"][0]["methods"][0]["name"],
            "run",
        )

        self.assertEqual(
            module["functions"][0]["name"],
            "helper",
        )

    def test_records_syntax_errors_without_crashing(self):

        result = self.analyzer.analyze()

        self.assertTrue(
            any(
                item["path"] == "broken.py"
                for item in result["parse_errors"]
            )
        )

    def test_skips_sensitive_and_ignored_paths(self):

        result = self.analyzer.analyze()

        joined = "\n".join(result["files"])

        self.assertNotIn(".env", joined)
        self.assertNotIn("secret.py", joined)
        self.assertNotIn("fake.py", joined)

    def test_reports_file_scan_truncation(self):

        analyzer = ProjectAnalyzer(
            self.root,
            max_files=1,
        )

        result = analyzer.analyze()

        self.assertTrue(
            result["truncated"]
        )

        self.assertEqual(
            result["total_files"],
            1,
        )

    def test_rejects_invalid_workspace(self):

        with self.assertRaises(NotADirectoryError):

            ProjectAnalyzer(
                self.root / "missing"
            )


if __name__ == "__main__":
    unittest.main()
