import unittest
from unittest.mock import Mock, patch

import httpx

from mini_agent import llm


class TestCallLLM(unittest.TestCase):

    def setUp(self):
        self.messages = [{"role": "user", "content": "hello"}]
        self.response_data = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "hello",
                    },
                    "finish_reason": "stop",
                }
            ]
        }

    def _successful_response(self):
        response = Mock()
        response.json.return_value = self.response_data
        response.raise_for_status.return_value = None
        return response

    @patch("mini_agent.llm.API_KEY", "test-key")
    @patch("mini_agent.llm.httpx.post")
    def test_successful_request_returns_message(self, mock_post):
        mock_post.return_value = self._successful_response()

        result = llm.call_llm(self.messages)

        self.assertEqual(result["message"]["content"], "hello")
        self.assertEqual(result["finish_reason"], "stop")
        mock_post.assert_called_once()
        self.assertEqual(
            mock_post.call_args.kwargs["timeout"],
            llm.REQUEST_TIMEOUT_SECONDS,
        )

    @patch("mini_agent.llm.API_KEY", "test-key")
    @patch("mini_agent.llm.time.sleep")
    @patch("mini_agent.llm.httpx.post")
    def test_retries_after_temporary_timeout(self, mock_post, mock_sleep):
        mock_post.side_effect = [
            httpx.ReadTimeout("temporary timeout"),
            self._successful_response(),
        ]

        result = llm.call_llm(self.messages)

        self.assertEqual(result["message"]["content"], "hello")
        self.assertEqual(mock_post.call_count, 2)
        mock_sleep.assert_called_once_with(llm.RETRY_DELAY_SECONDS)

    @patch("mini_agent.llm.API_KEY", "test-key")
    @patch("mini_agent.llm.time.sleep")
    @patch("mini_agent.llm.httpx.post")
    def test_stops_after_maximum_attempts(self, mock_post, mock_sleep):
        mock_post.side_effect = httpx.ReadTimeout("still timing out")

        with self.assertRaisesRegex(RuntimeError, "已尝试 3 次"):
            llm.call_llm(self.messages)

        self.assertEqual(
            mock_post.call_count,
            llm.MAX_REQUEST_ATTEMPTS,
        )
        self.assertEqual(mock_sleep.call_count, llm.MAX_REQUEST_ATTEMPTS - 1)

    @patch("mini_agent.llm.API_KEY", "test-key")
    @patch("mini_agent.llm.httpx.post")
    def test_does_not_retry_http_status_errors(self, mock_post):
        response = Mock()
        response.status_code = 401
        response.text = "unauthorized"
        mock_post.return_value = response
        mock_post.return_value.raise_for_status.side_effect = (
            httpx.HTTPStatusError(
                "unauthorized",
                request=httpx.Request("POST", "https://example.com"),
                response=httpx.Response(401, text="unauthorized"),
            )
        )

        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            llm.call_llm(self.messages)

        mock_post.assert_called_once()

    def test_rejects_empty_messages(self):
        with self.assertRaisesRegex(ValueError, "messages 不能为空"):
            llm.call_llm([])


if __name__ == "__main__":
    unittest.main()
