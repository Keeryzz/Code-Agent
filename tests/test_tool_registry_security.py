import json
import unittest
from unittest.mock import patch

from mini_agent.tool_registry import ToolRegistry


class TestToolRegistrySecurity(unittest.TestCase):

    def setUp(self):
        self.registry = ToolRegistry()

    def test_write_is_rejected_without_explicit_authorization(self):
        with patch("mini_agent.tool_registry.write_file") as mock_write:
            result = self.registry.execute(
                {
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "path": "src/example.py",
                            "content": "print('changed')",
                        }),
                    }
                },
                allow_file_writes=False,
            )

        self.assertIn("未获得用户授权", result)
        mock_write.assert_not_called()

    def test_restore_is_rejected_without_explicit_authorization(self):
        with patch("mini_agent.tool_registry.restore_file") as mock_restore:
            result = self.registry.execute(
                {
                    "function": {
                        "name": "restore_file",
                        "arguments": json.dumps({"path": "src/example.py"}),
                    }
                },
                allow_file_writes=False,
            )

        self.assertIn("未获得用户授权", result)
        mock_restore.assert_not_called()

    def test_unknown_tool_is_rejected(self):
        result = self.registry.execute({
            "function": {
                "name": "delete_everything",
                "arguments": "{}",
            }
        }, allow_file_writes=True)

        self.assertIn("工具不存在", result)


if __name__ == "__main__":
    unittest.main()
