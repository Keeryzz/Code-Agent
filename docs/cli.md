# LLM 通信模块学习笔记

对应源码：`src/mini_agent/llm.py`

## 1. 文件作用与设计目的

`llm.py` 负责 Code-Agent 与大语言模型 API 之间的通信。Agent 不直接处理 HTTP 请求细节，而是调用这里的 `call_llm()`，获得统一格式的模型响应。

模块主要负责：

- 从环境变量读取 API Key、Base URL 和模型名称。
- 将对话历史和可选工具定义组织成 API 请求。
- 发送 HTTP POST 请求。
- 对临时网络传输错误进行有限次数重试。
- 检查 HTTP 状态和 API 返回的数据结构。
- 将模型响应整理为 Agent 使用的统一字典。

## 2. 配置项

配置通过 `python-dotenv` 的 `load_dotenv()` 从项目 `.env` 文件加载：

- `DEEPSEEK_API_KEY`：API 密钥，没有配置时请求前直接报错。
- `DEEPSEEK_BASE_URL`：API 地址，默认 `https://api.deepseek.com`。
- `DEEPSEEK_MODEL`：模型名称，默认 `deepseek-flash`。
- `DEEPSEEK_TIMEOUT`：请求超时秒数，默认 `120`；CLI 启动时由统一配置模块先加载 `.env`，LLM 模块随后读取该值。

请求可靠性参数：

```python
REQUEST_TIMEOUT_SECONDS = float(os.getenv("DEEPSEEK_TIMEOUT", "120"))
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0
```

- 单次 HTTP 请求最多等待 120 秒。
- 临时传输错误最多尝试 3 次（包含第一次请求）。
- 第一次失败后等待 1 秒，第二次失败后等待 2 秒，再进行下一次尝试。

这些是模块级配置，方便统一调整和测试。

## 3. 核心函数 `call_llm()`

### 输入

```python
call_llm(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
)
```

- `messages`：对话消息列表，包含 system、user、assistant 或 tool 消息。
- `tools`：可选工具定义，通常来自 ToolRegistry 的 JSON Schema。

空消息列表会触发 `ValueError`；没有 API Key 会触发 `RuntimeError`。

### 请求数据

函数构造请求头和 payload：

- `model`：使用配置的模型。
- `messages`：完整对话消息。
- `stream=False`：当前采用非流式响应。
- `thinking`：当前请求关闭 thinking 模式。
- `tools` 和 `tool_choice="auto"`：只有提供工具定义时才加入 payload，让模型自行决定直接回答还是调用工具。

### 输出

成功时返回：

```python
{
    "message": {
        "role": "assistant",
        "content": "模型回答"
    },
    "finish_reason": "stop"
}
```

如果模型请求调用工具，`message` 中可能包含 `tool_calls`，`finish_reason` 通常为 `tool_calls`。Agent 根据这些字段决定下一步行为。

## 4. HTTP 请求与有限重试

函数使用 `httpx.post()` 发送请求，并设置 `timeout=REQUEST_TIMEOUT_SECONDS`。

请求循环最多执行 `MAX_REQUEST_ATTEMPTS` 次。只有 `httpx.TransportError` 这一类 HTTP 传输层错误会触发重试，例如连接失败或读取超时。

等待时间按尝试次数递增：

```text
第 1 次请求失败
    ↓ 等待 1 秒
第 2 次请求
    ↓ 如果仍失败，等待 2 秒
第 3 次请求
    ↓ 如果仍失败
抛出 RuntimeError
```

这里采用有限重试，而不是无限等待，避免 Agent 永远卡在一次 API 调用中。

### 为什么不重试所有错误？

HTTP 状态错误（例如 401、403、400）通常意味着密钥、权限或请求格式存在问题。重复发送相同请求通常不会解决问题，因此收到 `HTTPStatusError` 后会立即转换成包含状态码和响应内容的 `RuntimeError`。

模型在 HTTP 200 响应中返回的业务错误，也不会在这里自动重试。

## 5. 响应解析与数据检查

请求成功后，函数依次检查：

1. 响应正文能否解析为 JSON。
2. JSON 顶层是否为字典。
3. 是否包含 API 返回的 `error`。
4. `choices` 是否为非空列表。
5. 第一项 choice 是否为字典。
6. `message` 是否为字典。

这些检查可以尽早发现 API 返回格式异常，避免 Agent 在后续访问字典字段时出现难以定位的错误。

## 6. 模块调用关系

```text
Agent.chat()
    │
    ├── 生成对话 messages
    ├── 从 ToolRegistry 获取工具定义
    │
    ▼
call_llm(messages, tools)
    │
    ├── 组织 HTTP 请求
    ├── 发送请求 / 有限重试
    ├── 检查 HTTP 状态
    └── 解析 JSON 响应
    │
    ▼
返回统一结构
    │
    ▼
Agent 判断直接回答或执行 tool_calls
```

`llm.py` 不负责执行工具，也不负责维护任务状态。它只负责可靠地完成模型请求并返回结构化数据。

## 7. 涉及的 Python 与网络知识

- **环境变量**：通过 `os.getenv()` 读取运行配置，避免把密钥硬编码在源码中。
- **HTTP POST**：向模型 API 发送 JSON 请求。
- **JSON**：将 Python 字典编码为请求数据，并解析响应正文。
- **类型注解**：`list[dict[str, Any]]` 描述消息列表的结构。
- **异常继承**：`httpx.TransportError` 可以捕获多种传输层异常；`HTTPStatusError` 单独处理。
- **有限重试**：在临时网络故障时再次尝试，同时限制最大次数。
- **退避等待**：失败次数增加时，等待时间也增加，减少连续请求造成的压力。

## 8. 测试方式

项目根目录执行：

```bash
PYTHONPATH=src python -m unittest discover -s tests -p "test_llm.py" -v
```

`tests/test_llm.py` 使用 Mock 模拟 API，不会消耗真实 API 额度，主要验证：

- 正常响应能够被解析。
- 请求使用设定的超时时间。
- 临时超时后会重试并最终成功。
- 连续失败达到次数上限后停止。
- HTTP 状态错误不会被重复重试。
- 空消息列表会被拒绝。

## 9. 当前局限性

- 当前采用非流式请求，不支持逐 Token 输出。
- 重试仅针对 HTTP 传输层错误，不自动重试 HTTP 状态错误或模型业务错误。
- 请求超时默认 120 秒，可通过 `DEEPSEEK_TIMEOUT` 调整；仍可能因网络或服务端状态而失败。
- 重试不能保证请求一定成功，也不能代替 Agent 的任务持久化和恢复机制。
- 当前没有记录 Token 使用量、请求耗时或完整请求日志。
