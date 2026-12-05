
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

Agent 是项目的核心控制模块。

它负责接收用户任务、调用 LLM、管理工具调用，并协调 Planner、TaskManager、TaskStorage、ProjectAnalyzer、CodeSearch 和 CodebaseContext 完成任务。

## 2. 当前主要能力

- 多轮对话和上下文管理
- Agent Loop 和 Tool Calling
- 文件读写、文件搜索
- 白名单命令执行
- 文件写入授权
- 文件备份、Diff 和恢复
- 自主代码修复循环
- Planner 任务规划
- TaskManager 状态管理
- TaskStorage 任务持久化
- 任务恢复和动态重新规划
- 项目结构分析
- 关键词和 AST 符号搜索
- 项目上下文构建

## 3. 项目理解接口

### analyze_project()

调用 ProjectAnalyzer，返回项目文件、Python 模块、类、函数、导入关系和解析错误。

### search_code()

调用 CodeSearch.search()，根据关键词查找代码文本。

### search_symbols()

调用 CodeSearch.search_symbols()，通过 AST 查找类、函数和方法定义。

### build_code_context()

调用 CodebaseContext，将项目结构和相关代码搜索结果组合成有限长度的文本。

## 4. 三个项目理解模块的关系

```text
Agent
  ↓
CodebaseContext
  ├── ProjectAnalyzer
  │      └── 项目文件和 AST 结构
  │
  └── CodeSearch
         ├── 关键词搜索
         └── 符号搜索
  ↓
文本上下文
  ↓
Planner / LLM
```

## 5. 新的任务执行流程

```text
用户提出任务
    ↓
build_code_context()
    ↓
Planner.create_plan()
    ↓
TaskManager.create_task()
    ↓
逐步执行
    ↓
每一步重新构建相关代码上下文
    ↓
chat()
    ↓
ToolRegistry
    ↓
Tools
    ↓
更新任务状态
```

## 6. 关键设计

### 为什么每个任务步骤都重新构建上下文？

前面的步骤可能已经修改代码。

后续步骤需要尽量获取当前项目状态，而不是一直使用任务开始时的旧上下文。

### 为什么项目摘要不能代替 read_file？

静态分析主要提供代码导航信息，不一定包含完整源代码和真实运行时行为。

所以执行修改前仍然应该通过 read_file 读取目标文件。

## 7. 涉及的 Python 知识

- 类与实例属性
- 模块导入
- 函数封装和模块协作
- 列表与字典
- enumerate()
- 异常处理
- AST
- JSON
- 字符串拼接和长度限制

## 8. 当前局限性

- 项目分析目前重点支持 Python。
- 不支持完整运行时调用关系分析。
- 关键词检索不是语义向量检索。
- 每个任务步骤都会重新分析项目，较大型项目可能产生额外开销。
- 项目上下文只是导航线索，不能完全替代真实代码阅读。
- Agent 仍然需要结合测试和人工验收确认任务是否完成。
