
import os
from typing import Any

import httpx
from dotenv import load_dotenv


# 读取项目根目录下的 .env 配置
load_dotenv()

API_KEY = os.getenv("DEEPSEEK_API_KEY")
BASE_URL = os.getenv(
    "DEEPSEEK_BASE_URL",
    "https://api.deepseek.com",
).rstrip("/")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")


def call_llm(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    调用大语言模型。

    参数：
        messages: 对话历史
        tools: 提供给模型使用的工具定义

    返回：
        包含 message 和 finish_reason 的结构化响应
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

    # 有工具时，将工具定义发送给模型
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    try:
        response = httpx.post(
            f"{BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60.0,
        )

        response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"LLM API 请求失败：HTTP {exc.response.status_code}，"
            f"{exc.response.text}"
        ) from exc

    except httpx.RequestError as exc:
        raise RuntimeError(
            f"无法连接 LLM API：{exc}"
        ) from exc

    # 解析 JSON
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("LLM API 返回的不是有效 JSON") from exc

    if not isinstance(data, dict):
        raise RuntimeError("LLM API 返回的数据格式不正确")

    # 检查 API 是否在 HTTP 200 中返回了错误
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

