
# Tool Registry 工具注册表学习笔记

对应源码：`src/mini_agent/tool_registry.py`

## 1. 文件作用

ToolRegistry 统一管理所有工具。

它连接 LLM 的工具调用请求与 Python 实际函数。

## 2. 核心数据结构

### _tools

保存工具名称和 Python 函数之间的映射。

目前包括：

- list_files
- read_file
- write_file
- search_files
- run_command

### _definitions

保存提供给 LLM 的工具定义。

每个工具包含：

- 名称
- 功能描述
- 参数名称
- 参数类型
- 必要参数
- JSON Schema 约束

## 3. 核心函数

### get_definitions()

返回所有工具定义，供 LLM 了解可用能力。

### execute()

执行模型请求的工具。

流程：

1. 提取函数名称。
2. 在 _tools 中查找函数。
3. 解析 arguments。
4. 检查参数。
5. 执行 Python 函数。
6. 将结果转换为字符串返回。

## 4. run_command 的注册方式

```python
self._tools = {
    "run_command": run_command,
}
```

模型使用工具名称请求执行时，注册表就能定位对应函数。

工具定义中使用 enum 限制允许的命令。

但真正的命令验证仍然由 tools.py 完成。

## 5. 模块调用关系

```text
Agent
  ↓
ToolRegistry
  ↓
查找对应函数
  ↓
tools.py
  ↓
执行具体操作
  ↓
返回执行结果
```

## 6. 涉及的 Python 知识

- 类和对象
- 字典映射
- dict.get()
- JSON 解析
- **kwargs
- 类型检查
- 异常处理

## 7. 当前局限性

目前采用静态工具注册方式。

后续可以扩展：

- 动态注册工具
- 工具权限等级
- 用户审批
- 工具执行日志
