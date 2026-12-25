import os
from mini_agent.runtime import timed, checkpoint
import time
from typing import Any

import httpx
from dotenv import load_dotenv

from mini_agent.context_debug import debug_context


# 读取项目根目录下的 .env 配置
load_dotenv()

API_KEY = os.getenv("DEEPSEEK_API_KEY")
BASE_URL = os.getenv(
    "DEEPSEEK_BASE_URL",
    "https://api.deepseek.com",
).rstrip("/")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")

# 请求可靠性配置
REQUEST_TIMEOUT_SECONDS = float(os.getenv("DEEPSEEK_TIMEOUT", "120"))
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0


def call_llm(messages, tools=None):
    with timed("llm"):
        return _call_llm(messages, tools)


def _call_llm(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """调用大语言模型，并对临时网络错误进行有限次数重试。

    参数：
        messages: 对话历史
        tools: 提供给模型使用的工具定义

    返回：
        包含 message 和 finish_reason 的结构化响应

    注意：
        这里只重试 HTTP 传输层错误，不重试 HTTP 状态错误或
        模型返回的业务错误，避免掩盖配置、权限和请求格式问题。
    """

    if not messages:
        raise ValueError("messages 不能为空")

    if not API_KEY:
        raise RuntimeError("请在 .env 中配置 DEEPSEEK_API_KEY")

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": MODEL,
        "messages": messages,
        "stream": False,
        "thinking": {"type": "disabled"},
    }

    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    debug_context(messages, tools)
    response = None

    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        checkpoint()
        try:
            response = httpx.post(
                f"{BASE_URL}/chat/completions",
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            break

        except httpx.TransportError as exc:
            if attempt >= MAX_REQUEST_ATTEMPTS:
                raise RuntimeError(
                    f"无法连接 LLM API（已尝试 {attempt} 次）：{exc}"
                ) from exc

            time.sleep(RETRY_DELAY_SECONDS * attempt)

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"LLM API 请求失败：HTTP {exc.response.status_code}，"
                f"{exc.response.text}"
            ) from exc

    if response is None:
        raise RuntimeError("LLM API 请求未获得响应")

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("LLM API 返回的不是有效 JSON") from exc

    if not isinstance(data, dict):
        raise RuntimeError("LLM API 返回的数据格式不正确")

    if "error" in data:
        raise RuntimeError(f"LLM API 返回错误：{data['error']}")

    choices = data.get("choices")

    if not isinstance(choices, list) or not choices:
        raise RuntimeError("LLM API 没有返回有效的 choices")

    choice = choices[0]

    if not isinstance(choice, dict):
        raise RuntimeError("模型返回的 choice 数据格式不正确")

    message = choice.get("message")

    if not isinstance(message, dict):
        raise RuntimeError("模型没有返回有效的 message")

    return {
        "message": message,
        "finish_reason": choice.get("finish_reason"),
    }
