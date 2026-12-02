
# Tool Registry 工具注册表学习笔记

对应源码：`src/mini_agent/tool_registry.py`

## 1. 文件作用

ToolRegistry 负责统一管理 Agent 的工具。

它连接两个部分：

- LLM：了解有哪些工具可以调用。
- Python：根据模型的工具请求找到对应函数并执行。

## 2. 核心类：ToolRegistry

### __init__()

初始化工具注册表。

目前注册了：

- list_files

同时保存提供给 LLM 的工具定义。

### get_definitions()

返回工具定义列表。

工具定义包括：

- 工具名称
- 工具描述
- 参数名称
- 参数类型
- 必要参数

LLM 根据这些描述决定是否调用工具。

### execute()

接收模型返回的 tool_call。

执行过程：

1. 获取工具名称。
2. 获取模型提供的 JSON 参数。
3. 解析 JSON。
4. 根据工具名称查找 Python 函数。
5. 执行对应函数。
6. 返回执行结果。

## 3. 两种重要的数据结构

### 提供给 LLM 的工具定义

```python
{
    "type": "function",
    "function": {
        "name": "list_files",
        "description": "查看项目目录",
        "parameters": {}
    }
}
```

### LLM 返回的工具调用

```python
{
    "id": "call_xxx",
    "type": "function",
    "function": {
        "name": "list_files",
        "arguments": "{\"path\":\".\"}"
    }
}
```

前者告诉模型可以使用什么工具。

后者告诉程序模型想调用什么工具。

## 4. 模块调用关系

```text
Agent
  ↓
ToolRegistry
  ↓
查找工具
  ↓
执行 Python 函数
  ↓
返回结果
```

## 5. 涉及的 Python 知识

- 类和对象
- Python 字典
- JSON 解析
- 函数映射
- 字典 get()
- 函数动态调用
- 异常处理

## 6. 当前局限性

目前只注册了 list_files。

后续增加工具时，可以继续扩展注册表，并进一步增加参数校验、权限控制和工具执行日志。
