
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

`agent.py` 是 Agent 的核心控制模块。

负责接收用户输入、组织对话消息、管理消息历史、控制上下文长度，并调用 LLM 通信模块获取回答。

目前支持：
- 单轮对话
- 多轮对话
- 消息历史管理
- 基础上下文窗口管理

## 2. 核心设计

使用 Python 的 Agent 类管理运行状态。

通过 `self.messages` 保存当前 Agent 对象的对话历史。

不同 Agent 对象拥有独立的消息历史。

## 3. 核心变量

### MAX_HISTORY_TURNS

```python
MAX_HISTORY_TURNS = 10
```

表示最多保留 10 轮完整对话。

一轮对话包含：
- 一条 user 消息
- 一条 assistant 消息

当前采用固定轮数限制，而不是精确的 Token 预算。

## 4. 核心函数

### __init__()

初始化 Agent 对象，创建消息历史，并加入 system 系统提示词。

### chat()

处理用户输入的主要函数。

执行流程：

1. 验证用户输入。
2. 保存 user 消息。
3. 构造本次请求的上下文。
4. 调用 call_llm()。
5. 保存 assistant 消息。
6. 清理过早的历史。
7. 返回回答。

如果 LLM 请求失败，会移除本次未完成的 user 消息。

### _build_context_messages()

负责构造发送给 LLM 的消息列表。

保留：
- system 系统提示词
- 最近的历史对话
- 当前用户问题

最多包含 10 轮对话所需的消息。

### _trim_history()

负责清理 Agent 自己保存的历史。

只保留 system 消息和最近 10 轮完整对话。

## 5. 两个上下文管理函数的区别

| 函数 | 职责 |
|---|---|
| _build_context_messages() | 控制本次发送给模型的消息 |
| _trim_history() | 控制 Agent 自己保存的消息 |

前者负责构造请求，后者负责清理历史。

## 6. 核心执行流程

```text
用户输入
   ↓
chat()
   ↓
保存 user 消息
   ↓
_build_context_messages()
   ↓
call_llm()
   ↓
获取 assistant 回答
   ↓
保存 assistant 消息
   ↓
_trim_history()
   ↓
返回回答
```

## 7. 涉及的 Python 知识

- 类和对象
- 实例属性 self.messages
- 列表 append()
- 列表切片 [-n:]
- 列表解包 *
- 私有方法命名约定（下划线开头）
- try/except 异常处理

## 8. 测试方法

构造多轮对话后，检查：

1. system 消息是否始终保留。
2. 最多是否保留 10 轮完整对话。
3. 当前问题是否进入本次请求。
4. 旧消息是否被清理。

## 9. 当前实现的局限性

目前采用的是基于对话轮数的滑动窗口。

它并不是精确的 Token 长度管理。

例如：
- 一条简短消息可能只占用少量 Token。
- 一条很长的代码消息可能占用大量 Token。

因此，固定保留 10 轮并不保证请求一定不会超过模型的 Token 上限。

后续可以进一步实现：
- Token 计算
- 最大 Token 预算
- 长对话摘要
- 重要信息保留
- 历史消息持久化
