
import tempfile
import unittest
from pathlib import Path

from mini_agent.conversation_storage import (
    ConversationStorage,
    generate_title,
)


class TestGenerateTitle(unittest.TestCase):

    def test_removes_common_request_prefix(self):
        self.assertEqual(
            generate_title("帮我分析一下登录模块的安全问题"),
            "分析一下登录模块的安全问题",
        )

    def test_limits_title_length(self):
        title = generate_title(
            "这是一个非常长的用户输入" * 10,
            max_length=16,
        )

        self.assertLessEqual(len(title), 16)
        self.assertTrue(title.endswith("…"))


class TestConversationStorage(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = ConversationStorage(
            Path(self.temp_dir.name)
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_and_append_messages(self):
        record = self.storage.create("帮我分析登录模块")

        self.storage.append_message(
            record["conversation_id"],
            "user",
            "帮我分析登录模块",
        )

        self.storage.append_message(
            record["conversation_id"],
            "assistant",
            "先检查认证入口。",
        )

        loaded = self.storage.load(
            record["conversation_id"]
        )

        self.assertEqual(loaded["title"], "分析登录模块")

        self.assertEqual(
            [item["role"] for item in loaded["messages"]],
            ["user", "assistant"],
        )

        self.assertTrue(
            all(item.get("timestamp") for item in loaded["messages"])
        )

    def test_list_returns_conversation_summary(self):
        record = self.storage.create("解释 Python 装饰器")

        result = self.storage.list_conversations()

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["id"],
            record["conversation_id"],
        )
        self.assertEqual(result[0]["type"], "chat")
        self.assertEqual(result[0]["title"], "解释 Python 装饰器")

    def test_delete_removes_only_conversation_record(self):
        record = self.storage.create("测试删除")

        self.storage.delete(record["conversation_id"])

        with self.assertRaises(FileNotFoundError):
            self.storage.load(record["conversation_id"])

    def test_rejects_invalid_conversation_id(self):
        with self.assertRaises(ValueError):
            self.storage.load("../../outside")


if __name__ == "__main__":
    unittest.main()
