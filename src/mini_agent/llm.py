
import os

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


def call_llm(messages: list[dict[str, str]]) -> str:
    """
    调用大语言模型，并返回模型生成的文本。

    参数：
        messages: 对话消息列表

    返回：
        模型生成的文本内容
    """

    if not messages:
        raise ValueError("messages 不能为空")

    if not API_KEY:
        raise RuntimeError("请在 .env 中配置 DEEPSEEK_API_KEY")

    # 1. 设置 HTTP 请求头
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    # 2. 组织发送给模型的数据
    payload = {
        "model": MODEL,
        "messages": messages,
        "stream": False,
        "thinking": {"type": "disabled"},
    }

    # 3. 发送 HTTP POST 请求
    try:
        response = httpx.post(
            f"{BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60.0,
        )

        # 检查 HTTP 请求是否成功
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

    # 4. 将 JSON 响应转换为 Python 字典
    data = response.json()

    # 5. 提取模型生成的文本
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            f"无法识别模型返回的数据结构：{data}"
        ) from exc

    if not isinstance(content, str):
        raise RuntimeError("模型没有返回有效的文本内容")

    return content
