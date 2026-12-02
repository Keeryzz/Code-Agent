
# Tool Registry 工具注册表学习笔记

对应源码：`src/mini_agent/tool_registry.py`

## 1. 文件作用

ToolRegistry 是 Agent 的工具管理中心。

负责：
- 注册工具函数
- 提供工具定义
- 解析模型工具调用请求
- 找到对应 Python 函数
- 执行工具
- 控制敏感操作权限

## 2. 核心数据结构

### _tools

保存工具名称与 Python 函数之间的映射。

目前支持：

- list_files
- read_file
- write_file
- search_files
- run_command

### _definitions

向 LLM 提供工具名称、用途和参数定义。

## 3. 核心函数：execute()

函数定义：

```python
def execute(
    self,
    tool_call: dict,
    allow_file_writes: bool = False,
) -> str:
```

参数：

- tool_call：模型生成的工具调用请求
- allow_file_writes：本次任务是否允许写入文件

执行流程：

1. 检查工具调用结构。
2. 提取工具名称。
3. 找到对应 Python 函数。
4. 检查文件写入权限。
5. 解析 JSON 参数。
6. 调用 Python 函数。
7. 返回执行结果。

## 4. 文件写入授权机制

当模型请求 write_file 时：

```python
if tool_name == "write_file" and not allow_file_writes:
    return "文件修改未获得用户授权"
```

如果没有授权，工具不会执行。

即使模型生成了 write_file 调用请求，也无法绕过 Python 代码中的权限检查。

## 5. 为什么需要双重检查？

Agent 的系统提示词负责告诉模型什么操作是允许的。

ToolRegistry 的权限检查负责真正限制 Python 操作。

前者是行为指导，后者是实际执行限制。

不能把安全性完全建立在 LLM 遵守提示词的基础上。

## 6. 模块调用关系

```text
Agent.chat()
     ↓
ToolRegistry.execute()
     ↓
检查工具名称
     ↓
检查文件写入权限
     ↓
解析参数
     ↓
调用 tools.py
     ↓
返回执行结果
```

## 7. 涉及的 Python 知识

- 类和对象
- 布尔值
- 函数参数
- 字典映射
- JSON 解析
- 函数调用
- 条件判断
- 异常处理

## 8. 当前局限性

目前采用任务级文件写入授权。

即一次 chat() 调用中允许写入相关文件，但还没有实现精确到单个文件的审批、自动备份及回滚。
