
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

`agent.py` 是 Agent 的基础控制模块。

它负责接收用户输入、组织对话消息，并调用 LLM 通信模块获取模型回答。

当前版本只实现单轮消息处理，还不具备工具调用、记忆管理和自主循环能力。

## 2. 核心设计

Agent 和 LLM 通信模块采用职责分离的设计：

- `agent.py`：负责组织消息和协调模型调用。
- `llm.py`：负责发送 HTTP 请求、处理 API 响应。

Agent 不需要了解底层 HTTP 请求细节，只需要调用 `call_llm()`。

## 3. 核心函数：run_agent()

函数定义：

```python
def run_agent(user_input: str) -> str:
```

输入：
- `user_input`：用户输入的文本。

输出：
- `str`：大语言模型生成的回答。

执行流程：

1. 检查用户输入是否合法。
2. 使用 system 提示词和 user 输入构造 messages。
3. 调用 `call_llm(messages)`。
4. 获取模型返回的文本。
5. 将回答返回给调用者。

## 4. 关键代码解析

### SYSTEM_PROMPT

系统提示词，用于设定模型的身份和行为要求。

### messages

消息列表，采用字典列表的形式保存对话内容。

每条消息包含：
- `role`：消息角色。
- `content`：消息内容。

### call_llm(messages)

调用 `llm.py` 中的通信函数，将消息发送给大语言模型。

### return response

将模型生成的回答交还给调用者。

## 5. 模块调用关系

```text
用户
  ↓
run_agent()
  ↓
构造 messages
  ↓
call_llm(messages)
  ↓
DeepSeek API
  ↓
模型回答
  ↓
返回用户
```

## 6. 涉及的 Python 知识

- 函数与返回值
- 字符串类型检查：isinstance()
- 字符串处理：strip()
- Python 列表和字典
- 模块导入：from ... import ...
- 异常处理：raise

## 7. 测试方法

在项目根目录并激活虚拟环境后执行：

```python
from mini_agent.agent import run_agent

answer = run_agent("什么是 Python？")
print(answer)
```

预期结果：程序调用大语言模型，并打印模型生成的回答。

## 8. 当前模块的局限性

目前 Agent 只能处理一次用户输入。

尚未实现：

- 多轮对话与历史消息管理
- Agent Loop
- Tool Calling
- 文件读写
- 终端命令执行
- Memory

这些功能将在后续开发中逐步实现。
