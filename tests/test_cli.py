import unittest
from unittest.mock import Mock, patch

from mini_agent import cli


class TestCLI(unittest.TestCase):
    def test_no_command_prints_help(self):
        with patch("builtins.print") as mock_print:
            result = cli.main([])
        self.assertEqual(result, 0)

    @patch("mini_agent.cli.load_config")
    @patch("mini_agent.cli._create_agent")
    def test_analyze_command_outputs_json(self, mock_create_agent, mock_load_config):
        mock_load_config.return_value.project_root = "/project"
        agent = Mock()
        agent.analyze_project.return_value = {"files": ["main.py"]}
        mock_create_agent.return_value = agent

        with patch("builtins.print") as mock_print:
            result = cli.main(["analyze", "--json"])

        self.assertEqual(result, 0)
        agent.analyze_project.assert_called_once_with()
        self.assertIn('"main.py"', mock_print.call_args.args[0])

    @patch("mini_agent.cli.require_api_key")
    @patch("mini_agent.cli.load_config")
    @patch("mini_agent.cli._create_agent")
    def test_run_requires_explicit_write_flag(self, mock_create_agent, mock_load_config, mock_require_key):
        agent = Mock()
        agent.plan_and_execute.return_value = "任务已完成"
        mock_create_agent.return_value = agent

        result = cli.main(["run", "实现一个功能"])

        self.assertEqual(result, 0)
        agent.plan_and_execute.assert_called_once_with(
            "实现一个功能", allow_file_writes=False, max_replans=2
        )

    @patch("mini_agent.cli.require_api_key")
    @patch("mini_agent.cli.load_config")
    @patch("mini_agent.cli._create_agent")
    def test_run_can_receive_explicit_write_authorization(self, mock_create_agent, mock_load_config, mock_require_key):
        agent = Mock()
        agent.plan_and_execute.return_value = "任务已完成"
        mock_create_agent.return_value = agent

        result = cli.main([
            "run", "实现一个功能", "--allow-file-writes", "--max-replans", "1"
        ])

        self.assertEqual(result, 0)
        agent.plan_and_execute.assert_called_once_with(
            "实现一个功能", allow_file_writes=True, max_replans=1
        )

    @patch("mini_agent.cli.load_config")
    @patch("mini_agent.cli._create_agent")
    def test_tasks_command_does_not_require_api_key(self, mock_create_agent, mock_load_config):
        agent = Mock()
        agent.list_tasks.return_value = []
        mock_create_agent.return_value = agent

        result = cli.main(["tasks"])

        self.assertEqual(result, 0)
        agent.list_tasks.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
