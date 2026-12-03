
import unittest
from unittest.mock import patch

from mini_agent.agent import Agent, MAX_REPAIR_ATTEMPTS


class TestAgentRepair(unittest.TestCase):

    def setUp(self):
        """
        每个测试开始前创建一个新的 Agent。
        """

        self.agent = Agent()

    @staticmethod
    def make_check_result(passed: bool) -> dict:
        """
        构造模拟的检查结果。

        passed=True 表示检查通过；
        passed=False 表示检查失败。
        """

        status = "成功" if passed else "失败"

        return {
            "command": "fake-check",
            "passed": passed,
            "output": f"执行状态：{status}",
        }

    def test_requires_write_authorization(self):
        """
        测试：没有文件写入授权时，禁止启动自主修复。
        """

        with self.assertRaises(PermissionError):

            self.agent.repair_code(
                "修复代码",
                allow_file_writes=False,
            )

    def test_success_without_additional_retry(self):
        """
        测试：初次检查通过，不需要追加修复。
        """

        passed_checks = [
            self.make_check_result(True)
        ]

        with patch.object(
            self.agent,
            "chat",
            return_value="代码修改完成",
        ) as mock_chat:

            with patch.object(
                self.agent,
                "_run_repair_checks",
                return_value=passed_checks,
            ) as mock_checks:

                report = self.agent.repair_code(
                    "修复代码",
                    allow_file_writes=True,
                )

        self.assertIn(
            "自主代码修复结果：通过",
            report,
        )

        self.assertIn(
            "追加修复次数：0/3",
            report,
        )

        mock_chat.assert_called_once()
        mock_checks.assert_called_once()

    def test_retries_after_failed_checks(self):
        """
        测试：第一次检查失败后，能够再次尝试修复。
        """

        failed_checks = [
            self.make_check_result(False)
        ]

        passed_checks = [
            self.make_check_result(True)
        ]

        with patch.object(
            self.agent,
            "chat",
            return_value="尝试修复代码",
        ) as mock_chat:

            with patch.object(
                self.agent,
                "_run_repair_checks",
                side_effect=[
                    failed_checks,
                    passed_checks,
                ],
            ) as mock_checks:

                report = self.agent.repair_code(
                    "修复代码",
                    allow_file_writes=True,
                    max_repair_attempts=2,
                )

        self.assertIn(
            "自主代码修复结果：通过",
            report,
        )

        self.assertIn(
            "追加修复次数：1/2",
            report,
        )

        # 第一次执行任务 + 一次追加修复
        self.assertEqual(mock_chat.call_count, 2)

        # 初次检查 + 修复后的检查
        self.assertEqual(mock_checks.call_count, 2)

    def test_stops_after_maximum_retry_count(self):
        """
        测试：始终检查失败时，达到次数上限后停止。
        """

        failed_checks = [
            self.make_check_result(False)
        ]

        with patch.object(
            self.agent,
            "chat",
            return_value="尝试修复代码",
        ) as mock_chat:

            with patch.object(
                self.agent,
                "_run_repair_checks",
                side_effect=[
                    failed_checks,
                    failed_checks,
                    failed_checks,
                    failed_checks,
                ],
            ) as mock_checks:

                report = self.agent.repair_code(
                    "修复代码",
                    allow_file_writes=True,
                    max_repair_attempts=3,
                )

        self.assertIn(
            "自主代码修复结果：未通过",
            report,
        )

        self.assertIn(
            "追加修复次数：3/3",
            report,
        )

        # 一次初始任务 + 三次追加修复
        self.assertEqual(mock_chat.call_count, 4)

        # 一共检查四次
        self.assertEqual(mock_checks.call_count, 4)

    def test_rejects_retry_count_above_limit(self):
        """
        测试：不允许将最大修复次数设置得超过系统上限。
        """

        with self.assertRaises(ValueError):

            self.agent.repair_code(
                "修复代码",
                allow_file_writes=True,
                max_repair_attempts=MAX_REPAIR_ATTEMPTS + 1,
            )


if __name__ == "__main__":
    unittest.main()
