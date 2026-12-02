
# LLM 通信模块学习笔记

对应源码：`src/mini_agent/llm.py`

## 1. 文件作用

负责 Agent 与大语言模型之间的通信。

主要职责：
- 读取 API Key 和模型配置
- 组织 HTTP 请求
- 发送对话消息和工具定义
- 接收模型响应
- 解析结构化响应

## 2. 核心函数：call_llm()

输入：

- messages：对话历史
- tools：可供模型使用的工具定义

输出：

```python
{
    "message": {
        "role": "assistant",
        "content": "模型回答"
    },
    "finish_reason": "stop"
}
```

当模型决定调用工具时，message 中会包含 tool_calls，finish_reason 通常为 tool_calls。

## 3. 关键代码解析

### httpx.post()

发送 HTTP POST 请求，将消息和工具定义发送给 DeepSeek。

### payload

包含：
- model：模型名称
- messages：对话历史
- tools：工具定义
- tool_choice：工具选择方式

### tool_choice = auto

允许模型自己判断：
- 直接生成回答
- 调用一个或多个工具

### response.json()

将 API 返回的 JSON 转换成 Python 字典。

### choices[0]["message"]

获取模型生成的消息。

### finish_reason

用于判断模型为什么停止生成。

常见情况：
- stop：正常完成
- tool_calls：请求调用工具
- length：输出达到长度限制
- content_filter：输出受到内容过滤影响

## 4. 模块调用关系

```text
agent.py
  ↓
call_llm(messages, tools)
  ↓
DeepSeek API
  ↓
结构化响应
  ↓
返回 Agent
```

## 5. 涉及的 Python 知识

- httpx
- HTTP POST
- JSON 解析
- Python 字典
- 函数参数
- 类型注解
- 异常处理

## 6. 当前局限性

目前只实现非流式请求。

后续可以增加流式输出、Token 使用量统计和请求重试。
