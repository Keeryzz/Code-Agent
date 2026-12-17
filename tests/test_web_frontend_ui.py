"""统一历史界面和安全 Markdown 渲染相关的静态集成检查。"""

import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from mini_agent.web.app import create_app


STATIC_DIR = Path(__file__).resolve().parents[1] / "src" / "mini_agent" / "web" / "static"


class TestWebFrontendUI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())

    def test_homepage_contains_unified_history_elements(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="history-list"', response.text)
        self.assertIn('id="chat-history-list"', response.text)
        self.assertIn('id="task-history-list"', response.text)
        self.assertIn('id="refresh-history-button"', response.text)
        self.assertIn("普通对话", response.text)
        self.assertIn("Coding Task", response.text)

    def test_javascript_uses_conversation_api_and_markdown_escape(self):
        response = self.client.get("/static/app.js")
        self.assertEqual(response.status_code, 200)
        for expected in (
            'apiRequest("/conversations")',
            '"/chat"',
            'function renderHistoryItems(items, target, emptyText)',
            'state.conversations.filter((item) => item.type !== "task")',
            'state.conversations.filter((item) => item.type === "task")',
            'elements.chatHistoryList',
            'elements.taskHistoryList',
            "conversation_id: state.currentConversationId",
            "function renderMarkdown(value)",
            "function escapeHTML(value)",
            "window.confirm(",
            "LAST_OPENED_KEY",
            "data-delete-id",
        ):
            self.assertIn(expected, response.text)

    def test_chat_and_task_history_have_separate_render_targets(self):
        response = self.client.get("/static/app.js")
        self.assertEqual(response.status_code, 200)
        source = response.text
        self.assertIn('document.getElementById("chat-history-list")', source)
        self.assertIn('document.getElementById("task-history-list")', source)
        self.assertIn('renderHistoryItems(chats, elements.chatHistoryList', source)
        self.assertIn('renderHistoryItems(tasks, elements.taskHistoryList', source)
        # 普通聊天和 Coding Task 仍各自使用独立内容面板。
        self.assertIn('showPanel("conversation")', source)
        self.assertIn('showPanel("task")', source)

    def test_markdown_css_rules_exist(self):
        response = self.client.get("/static/styles.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn(".history-item", response.text)
        self.assertIn(".history-groups", response.text)
        self.assertIn(".history-group-title", response.text)
        self.assertIn(".message-content pre", response.text)
        self.assertIn(".task-history-messages", response.text)

    def test_frontend_documentation_mentions_security_boundary(self):
        docs = (STATIC_DIR.parent.parent.parent.parent / "docs" / "web_frontend_js.md")
        if docs.exists():
            content = docs.read_text(encoding="utf-8")
            self.assertIn("escapeHTML", content)
            self.assertIn("localStorage", content)


if __name__ == "__main__":
    unittest.main()
