
import os
import unittest
from unittest.mock import patch

from mini_agent.config import load_config


class TestLoadConfig(unittest.TestCase):
    def test_loads_defaults_without_exposing_api_key(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("mini_agent.config.load_dotenv"),
        ):
            config = load_config()

            self.assertEqual(
                config.api_base_url,
                "https://api.deepseek.com",
            )
            self.assertEqual(config.model, "deepseek-flash")
            self.assertEqual(config.request_timeout_seconds, 120.0)
            self.assertFalse(config.has_api_key)
            self.assertNotIn("API_KEY", repr(config))

    def test_reads_runtime_overrides(self):
        with (
            patch.dict(os.environ, {
                "DEEPSEEK_BASE_URL": "https://example.test/v1/",
                "DEEPSEEK_MODEL": "test-model",
                "DEEPSEEK_TIMEOUT": "45",
                "CODE_AGENT_LOG_LEVEL": "debug",
            }, clear=True),
            patch("mini_agent.config.load_dotenv"),
        ):
            config = load_config()

            self.assertEqual(
                config.api_base_url,
                "https://example.test/v1",
            )
            self.assertEqual(config.model, "test-model")
            self.assertEqual(config.request_timeout_seconds, 45.0)
            self.assertEqual(config.log_level, "DEBUG")

    def test_rejects_invalid_timeout(self):
        with (
            patch.dict(os.environ, {"DEEPSEEK_TIMEOUT": "fast"}, clear=True),
            patch("mini_agent.config.load_dotenv"),
        ):
            with self.assertRaisesRegex(ValueError, "必须是数字"):
                load_config()

    def test_rejects_invalid_log_level(self):
        with (
            patch.dict(os.environ, {"CODE_AGENT_LOG_LEVEL": "VERBOSE"}, clear=True),
            patch("mini_agent.config.load_dotenv"),
        ):
            with self.assertRaisesRegex(ValueError, "日志级别"):
                load_config()


if __name__ == "__main__":
    unittest.main()
