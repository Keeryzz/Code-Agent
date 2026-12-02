
# Tool Registry 工具注册表学习笔记

对应源码：`src/mini_agent/tool_registry.py`

## 1. 文件作用

ToolRegistry 是工具管理中心。

负责：
- 注册 Python 工具函数
- 向 LLM 提供工具定义
- 根据模型返回的工具名称找到函数
- 解析工具参数
- 执行对应函数

## 2. 核心数据结构

### _tools

Python 工具函数映射表：

```python
self._tools = {
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
    "search_files": search_files,
}
```

Key 是工具名称，Value 是 Python 函数。

### _definitions

提供给 LLM 的工具定义。

包含：
- 工具名称
- 功能描述
- 参数名称
- 参数类型
- 必须提供的参数

注意：工具定义不是 Python 函数，而是告诉模型如何请求这些函数的数据结构。

## 3. 核心函数

### get_definitions()

返回所有工具定义。

由 Agent 调用，再通过 llm.py 发送给模型。

### execute()

根据模型返回的 tool_call 执行对应 Python 函数。

执行流程：

1. 获取工具名称。
2. 从 _tools 中查找函数。
3. 解析 arguments JSON。
4. 检查参数类型。
5. 使用关键字参数解包调用函数。
6. 返回执行结果。

## 4. 重要代码解析

### self._tools.get(tool_name)

根据模型提供的工具名称找到对应函数。

### json.loads()

将模型生成的 JSON 字符串转换为 Python 字典。

### tool_function(**arguments)

将字典中的参数解包成函数的关键字参数。

例如：

```python
arguments = {"path": "README.md"}

tool_function(**arguments)
```

相当于：

```python
tool_function(path="README.md")
```

## 5. 模块调用关系

```text
Agent
  ↓
ToolRegistry.get_definitions()
  ↓
LLM

LLM 返回 tool_call
  ↓
ToolRegistry.execute()
  ↓
找到对应 Python 函数
  ↓
tools.py
  ↓
返回工具执行结果
```

## 6. 涉及的 Python 知识

- 类和对象
- 字典
- dict.get()
- JSON 解析
- **kwargs 参数解包
- 函数映射
- 异常处理

## 7. 当前支持的工具

- list_files
- read_file
- write_file
- search_files

后续可以继续扩展终端命令执行、代码测试等能力。
