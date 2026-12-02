
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

agent.py 是 Code Agent 的核心控制模块。

负责接收用户任务、管理消息历史、调用 LLM、执行工具，并控制 Agent Loop。

## 2. 当前工具能力

Agent 目前可以使用：

- list_files：查看目录
- read_file：读取文件
- write_file：写入文件
- search_files：搜索代码
- run_command：执行允许的开发检查命令

## 3. 核心类：Agent

### __init__()

初始化系统提示词、消息历史和 ToolRegistry。

### chat()

Agent 的主要执行函数。

执行过程：

1. 接收用户输入。
2. 调用 LLM。
3. 判断是否请求工具。
4. 通过 ToolRegistry 执行工具。
5. 将工具结果加入消息历史。
6. 再次调用 LLM。
7. 返回最终回答。

## 4. Agent Loop

```text
用户输入
   ↓
调用 LLM
   ↓
检查工具请求
   │
   ├── 普通回答
   │      ↓
   │   返回结果
   │
   └── 工具调用
          ↓
      Tool Registry
          ↓
      执行工具
          ↓
      获取 stdout / stderr 等结果
          ↓
      保存 tool 消息
          ↓
      再次调用 LLM
```

## 5. 命令执行机制

用户要求检查代码时，模型可以请求 run_command。

目前只允许：
- Python 语法编译检查
- unittest 测试发现
- Git 状态检查

执行结果返回模型后，模型可以根据退出码和输出判断是否成功。

## 6. 重要设计思想

### 职责分离

- Agent：协调任务。
- LLM：决定下一步。
- ToolRegistry：管理工具。
- Tools：真正执行操作。

### 受限命令执行

不允许模型直接执行任意 Shell 命令。

由 Python 对命令进行白名单验证。

### 执行结果反馈

Agent 不应该只知道命令是否执行，而应该把命令输出和退出码反馈给 LLM，使模型能够基于真实执行结果继续处理。

## 7. 涉及的 Python 知识

- 类和对象
- 子进程
- 函数调用
- 字典与列表
- for 循环
- continue
- 异常处理
- 模块导入

## 8. 当前局限性

目前没有开放任意终端命令，也没有实现进程级沙箱、命令审批和自动修复机制。

后续可以进一步完善代码测试、错误分析和权限管理。
