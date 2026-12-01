
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

`agent.py` 是 Agent 的核心控制模块。

负责接收用户输入、组织对话消息、管理消息历史，并调用 LLM 通信模块获取回答。

当前实现支持多轮对话，但还没有实现工具调用和自主执行循环。

## 2. 核心设计

本模块使用 Python 的类和对象管理 Agent 状态。

通过创建 `Agent` 对象，将消息历史保存在对象的实例属性 `self.messages` 中。

同一个对象可以持续保存多轮对话，不同对象之间的消息历史相互独立。

## 3. 核心类：Agent

### __init__()

初始化 Agent 对象。

创建消息历史列表，并加入 system 系统提示词。

### chat()

函数定义：

```python
def chat(self, user_input: str) -> str:
```

输入：
- `user_input`：用户输入的文本。

输出：
- `str`：模型生成的回答。

执行流程：

1. 检查用户输入。
2. 将用户消息加入历史列表。
3. 将完整消息历史传递给 call_llm()。
4. 获取模型回答。
5. 将 assistant 消息加入历史列表。
6. 返回模型回答。

如果模型调用失败，会移除本次用户消息，并重新抛出异常。

## 4. 消息历史结构

假设用户进行了两轮对话，消息列表如下：

```python
[
    {"role": "system", "content": "系统提示词"},
    {"role": "user", "content": "我叫小明"},
    {"role": "assistant", "content": "你好，小明"},
    {"role": "user", "content": "我叫什么？"},
    {"role": "assistant", "content": "你叫小明"}
]
```

每轮调用模型时，都会将当前完整消息历史发送给 LLM。

## 5. 模块调用关系

```text
用户
  ↓
Agent.chat()
  ↓
保存 user 消息
  ↓
call_llm(self.messages)
  ↓
DeepSeek API
  ↓
返回模型回答
  ↓
保存 assistant 消息
  ↓
返回用户
```

## 6. 涉及的 Python 知识

- class：定义类
- 对象：通过类创建实例
- __init__()：初始化对象
- self：访问当前对象的数据
- 实例属性：保存对象自己的状态
- append()：向列表末尾添加元素
- try/except：异常处理

## 7. 测试方法

```python
from mini_agent.agent import Agent

agent = Agent()

print(agent.chat("我叫小明"))
print(agent.chat("我叫什么？"))
```

预期结果：

第二次对话能够根据第一轮对话回答用户的名字。

## 8. 当前模块的局限性

目前消息历史仅保存在内存中。

因此：

- 同一个 Agent 对象可以保留多轮对话。
- 创建新的 Agent 对象会产生新的消息历史。
- 程序关闭后，历史消息不会自动保存。
- 消息会持续增加，暂时没有上下文长度管理。

后续可以继续实现会话管理、历史持久化和上下文压缩。
