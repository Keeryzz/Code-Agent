
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

agent.py 是 Code Agent 的核心控制模块。

负责接收用户任务、管理对话历史、协调 LLM 和 Tool Registry，并控制 Agent Loop。

## 2. 核心设计

Agent 使用：

- llm.py：与大模型通信。
- tool_registry.py：管理和执行工具。
- tools.py：实际执行文件操作。

Agent 不直接实现具体文件操作，而是将工具调用请求交给 Tool Registry。

## 3. 核心类：Agent

### __init__()

初始化：
- system 消息
- 消息历史
- ToolRegistry 对象

### chat()

Agent 的主要执行函数。

负责：
1. 接收用户输入。
2. 调用 LLM。
3. 检查模型是否请求调用工具。
4. 执行工具。
5. 保存工具执行结果。
6. 再次调用模型。
7. 返回最终回答。

## 4. 当前支持的工具

| 工具 | 作用 |
|---|---|
| list_files | 查看项目目录 |
| read_file | 读取代码和文档 |
| write_file | 创建或修改文件 |
| search_files | 搜索项目内容 |

## 5. Agent Loop 执行流程

```text
用户任务
  ↓
Agent.chat()
  ↓
调用 LLM
  ↓
模型决定是否使用工具
  │
  ├── 不使用工具
  │      ↓
  │   返回最终答案
  │
  └── 使用工具
         ↓
      ToolRegistry
         ↓
      执行 Python 函数
         ↓
      保存 tool 结果
         ↓
      再次调用 LLM
         ↓
      继续判断
```

## 6. 关键设计思想

### 职责分离

Agent 不直接读取或写入文件。

它只负责协调流程。

具体操作由 tools.py 执行。

### 动态工具管理

Agent 不需要知道工具的具体实现。

Tool Registry 负责根据工具名称找到对应函数。

因此增加工具时，通常不需要修改 Agent Loop 本身。

### 历史消息管理

一个用户任务可能包含多条 assistant 和 tool 消息。

_trim_history() 按完整用户对话轮次整理历史，避免删除未完成的工具调用过程。

## 7. 安全机制

- 文件访问限制在项目目录内。
- 敏感文件不可访问。
- 文件读取和搜索有大小上限。
- 写入默认不覆盖已有文件。
- Agent 有最大循环次数限制。

## 8. 涉及的 Python 知识

- 类和对象
- 实例属性
- for 循环
- continue
- 列表和字典
- 函数调用
- 异常处理
- 模块导入

## 9. 当前局限性

目前实现了基本文件操作，但还没有：
- 终端命令执行
- 自动运行测试
- 代码补丁和差异审查
- 长期 Memory
- 更完善的权限审批机制
