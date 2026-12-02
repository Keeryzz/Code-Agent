

# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

agent.py 是 Code Agent 的核心控制模块。

负责：
- 接收用户输入
- 管理对话历史
- 调用大语言模型
- 判断模型是否请求调用工具
- 协调工具执行
- 将工具结果反馈给模型
- 返回最终回答

## 2. 核心类：Agent

### __init__()

初始化：
- system 消息
- 消息历史
- ToolRegistry 工具注册表

### chat()

Agent 的主要执行入口。

输入：
- user_input：用户任务。

输出：
- str：模型最终回答。

## 3. Agent Loop 核心机制

核心流程：

```text
用户输入
  ↓
保存 user 消息
  ↓
调用 LLM
  ↓
检查模型响应
  │
  ├── 普通回答
  │      ↓
  │   返回用户
  │
  └── tool_calls
         ↓
      ToolRegistry
         ↓
      执行工具
         ↓
      保存 tool 结果
         ↓
      再次调用 LLM
```

## 4. 核心变量

### MAX_HISTORY_TURNS

控制保留的用户对话轮数。

### MAX_AGENT_STEPS

控制单次用户任务最多调用模型的次数，防止无限循环。

## 5. 关键函数

### _get_recent_turn_messages()

按照用户对话轮次整理消息。

一个完整轮次可以包含多次工具调用和工具结果。

### _build_context_messages()

构造本次发送给 LLM 的完整上下文。

### _trim_history()

删除过早的完整对话轮次。

### chat()

负责整个 Agent Loop。

## 6. 工具调用机制

模型请求工具时会返回 tool_calls。

Agent 将请求交给：

```python
self.tool_registry.execute(tool_call)
```

获得执行结果后，添加 tool 消息：

```python
{
    "role": "tool",
    "tool_call_id": tool_call_id,
    "content": result
}
```

然后再次调用 LLM。

注意：tool_call_id 用来关联工具请求和工具执行结果。

## 7. 异常处理

chat() 记录本次用户任务开始前的消息长度。

如果执行过程中出现异常，会删除本次任务产生的消息，保护之前已经完成的对话历史。

## 8. 涉及的 Python 知识

- 类和对象
- 实例属性
- for 循环
- continue
- 列表操作
- 字典操作
- 函数调用
- 异常处理
- 模块导入

## 9. 当前局限性

目前仅有 list_files 工具。

尚未实现：

- 文件读取
- 文件修改
- 终端命令执行
- Token 精确预算
- 长期记忆
- 工具权限分级
