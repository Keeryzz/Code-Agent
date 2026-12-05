
import tempfile
import unittest
from pathlib import Path

from mini_agent.code_search import CodeSearch


class TestCodeSearch(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "src" / "sample").mkdir(parents=True)

        self.source = (
            self.root / "src" / "sample" / "service.py"
        )

        self.source.write_text(
            "class UserService:\n"
            "    def authenticate(self, username):\n"
            "        return check_password(username)\n\n"
            "def check_password(username):\n"
            "    return username == 'admin'\n",
            encoding="utf-8",
        )

        (self.root / "README.md").write_text(
            "This project contains a UserService module.",
            encoding="utf-8",
        )

        (self.root / ".env").write_text(
            "API_KEY=secret",
            encoding="utf-8",
        )

        self.searcher = CodeSearch(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_search_finds_text_and_context(self):

        results = self.searcher.search(
            "authenticate"
        )

        self.assertTrue(results)

        self.assertEqual(
            results[0]["path"],
            "src/sample/service.py",
        )

        self.assertIn(
            "check_password",
            results[0]["snippet"],
        )

    def test_search_finds_identifier(self):

        results = self.searcher.search(
            "UserService"
        )

        self.assertTrue(
            any(
                item["path"] == "src/sample/service.py"
                for item in results
            )
        )

    def test_search_symbols_finds_definitions(self):

        classes = self.searcher.search_symbols(
            "UserService"
        )

        functions = self.searcher.search_symbols(
            "check_password"
        )

        self.assertEqual(
            classes[0]["kind"],
            "class",
        )

        self.assertEqual(
            functions[0]["kind"],
            "function",
        )

        self.assertIn(
            "def check_password",
            functions[0]["snippet"],
        )

    def test_search_does_not_read_env_files(self):

        self.assertEqual(
            self.searcher.search("API_KEY"),
            [],
        )

    def test_rejects_parent_path_traversal(self):

        with self.assertRaises(ValueError):

            self.searcher.search(
                "anything",
                path="../outside",
            )

    def test_rejects_ignored_path(self):

        with self.assertRaises(PermissionError):

            self.searcher.search(
                "anything",
                path=".env",
            )


if __name__ == "__main__":
    unittest.main()
