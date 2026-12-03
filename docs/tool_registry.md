
# Tool Registry 工具注册表学习笔记

对应源码：`src/mini_agent/tool_registry.py`

## 1. 文件作用

ToolRegistry 负责统一管理工具，连接 LLM 的工具调用请求和 Python 的实际函数。

目前注册了七个工具：

- list_files
- read_file
- write_file
- search_files
- run_command
- get_file_diff
- restore_file

## 2. 核心数据结构

### _tools

保存工具名称与 Python 函数的映射。

### _definitions

向 LLM 提供工具的名称、功能描述和 JSON Schema 参数定义。

## 3. 核心函数：execute()

执行过程：

1. 获取模型请求的工具名称。
2. 查找对应 Python 函数。
3. 检查是否需要写入权限。
4. 解析模型生成的 JSON 参数。
5. 调用 Python 函数。
6. 返回执行结果。

## 4. 文件权限控制

以下两个工具会改变文件：

- write_file
- restore_file

因此必须检查：

```python
if tool_name in {"write_file", "restore_file"}:
    if not allow_file_writes:
        return "没有获得授权"
```

get_file_diff 只读取文件和备份，不修改数据，因此不需要写入权限。

## 5. 模块调用关系

```text
Agent.chat()
    ↓
ToolRegistry.execute()
    ↓
检查工具权限
    ↓
解析工具参数
    ↓
tools.py
    ↓
执行文件操作
    ↓
返回结果
```

## 6. 涉及的 Python 知识

- 类和对象
- 字典映射
- dict.get()
- JSON
- 集合
- 布尔值
- 条件判断
- 函数调用
- 异常处理

## 7. 当前局限性

目前采用任务级文件写入授权。

尚未支持精确到单个文件的权限列表、图形审批界面和多文件事务。
