
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

agent.py 是 Code Agent 的核心控制模块。

它负责接收用户任务、调用 LLM、管理工具调用过程、维护对话历史，并协调 Planner、Task Manager 和 ToolRegistry 完成任务。

## 2. 当前主要能力

- 多轮对话和上下文管理
- Agent Loop 和 Tool Calling
- 文件读写、文件搜索
- 白名单命令执行
- 文件写入授权
- 文件备份、Diff 和恢复
- 自主代码修复循环
- 任务规划与执行
- 任务状态管理

## 3. 核心方法

### chat()

普通 Agent 执行入口。

接收用户任务，调用 LLM，根据模型返回的工具调用执行工具，最后返回模型回答。

通过 MAX_AGENT_STEPS 限制一次任务的模型调用轮数。

### repair_code()

自主代码修复入口。

主要流程：

1. 调用 chat() 执行初次修改。
2. 运行语法检查和单元测试。
3. 检查是否全部通过。
4. 如果失败，将错误输出反馈给 LLM。
5. 再次修改并重新检查。
6. 达到通过条件或最大修复次数后停止。

### plan_and_execute()

任务规划与执行入口。

主要流程：

1. 调用 Planner 生成任务计划。
2. 调用 TaskManager 创建任务状态。
3. 按顺序遍历任务步骤。
4. 调用 TaskManager.start_step() 更新状态。
5. 调用 chat() 执行当前步骤。
6. 成功时调用 complete_step()。
7. 异常时调用 fail_step() 并停止后续步骤。
8. 汇总最终执行结果。

### get_task_state()

获取最近一次计划任务的当前状态。

返回 TaskManager 保存的独立状态副本。

## 4. Agent、Planner 和 Task Manager 的关系

Planner 负责规划。

Task Manager 负责状态记录。

Agent 负责执行和协调。

```text
用户任务
   ↓
Agent
   ↓
Planner
   ↓
生成任务计划
   ↓
TaskManager 创建任务状态
   ↓
Agent 按步骤执行
   ↓
chat()
   ↓
ToolRegistry
   ↓
Tools
   ↓
TaskManager 更新步骤状态
   ↓
生成执行报告
```

## 5. 任务状态

整个任务：

- planned：已经生成计划。
- running：正在执行。
- completed：所有步骤均已完成交互。
- failed：某一步执行失败。

单个步骤：

- pending：待执行。
- running：执行中。
- completed：Agent 正常返回结果。
- failed：执行出现异常。

注意：completed 不代表预期结果已经得到独立验证。

## 6. 涉及的 Python 知识

- 类和实例属性
- 函数调用与模块协作
- 列表与字典
- enumerate()
- 异常处理
- 深拷贝 deepcopy()
- while 循环与终止条件
- 状态机基础思想
- Mock 单元测试

## 7. 当前局限性

- Agent 的历史消息保存在内存中。
- TaskManager 当前只保存最近一次任务状态。
- 程序退出后任务状态不会保留。
- 任务失败后会停止后续步骤。
- 当前没有自动动态重规划能力。
- 步骤执行返回结果不等于预期结果已经得到独立验证。
