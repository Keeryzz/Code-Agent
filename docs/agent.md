
# Agent 模块学习笔记

对应源码：`src/mini_agent/agent.py`

## 1. 文件作用

Agent 是项目的核心控制模块，负责组织 LLM、工具、Planner、TaskManager 和 TaskStorage 协作完成用户任务。

## 2. 主要入口

### chat()

普通 Agent Loop。

调用 LLM，根据返回的 Tool Calling 请求执行工具，并把工具结果放回对话上下文，直到模型返回最终文本或达到最大调用轮数。

### repair_code()

执行自主代码修复循环：

先完成初次修改，再运行固定检查命令；如果检查失败，将真实输出反馈给 LLM，最多追加修复 3 次。

### plan_and_execute()

调用 Planner 创建计划，TaskManager 创建并持久化任务，然后逐步执行计划。

执行异常时触发动态重新规划。

### resume_task()

根据 task_id 从本地 JSON 加载任务。

若发现程序在步骤执行中中断，会将该步骤改为 interrupted；恢复前将其重新设为 pending，并要求 LLM 先检查当前文件状态，避免重复修改。

恢复任务时不会继承此前的文件写入授权。调用者必须重新传入 allow_file_writes=True 才允许恢复后修改文件。

### list_tasks() / get_task_state()

分别列出本地历史任务摘要和读取当前 Agent 对象加载的任务状态。

## 3. 任务生命周期

```text
用户任务
  ↓
Planner.create_plan()
  ↓
TaskManager.create_task()
  ↓ 保存 JSON
Agent 逐步执行
  ├── 成功：complete_step()
  └── 异常：fail_step()
                ↓
          Planner.replan_task()
                ↓
          TaskManager.apply_replan()
                ↓
          继续执行新计划

程序中断
  ↓
TaskManager.load_task()
  ↓
标记 interrupted
  ↓
Agent.resume_task()
  ↓
重新检查实际文件状态
  ↓
继续执行未完成步骤
```

## 4. 动态重新规划的触发条件

当前版本在 chat() 执行步骤时抛出异常后触发重新规划，例如 API 请求失败或 Agent 超过最大工具调用轮数。

重新规划最多尝试 2 次。

普通工具函数失败如果只是作为字符串返回给 LLM，而没有向上抛出异常，不一定触发动态重新规划。这是当前版本的限制。

## 5. 权限安全

- chat() 通过 allow_file_writes 将授权传递给 ToolRegistry。
- repair_code() 必须明确获得文件写入授权。
- resume_task() 每次恢复都重新要求授权，不沿用历史授权。
- 自动任务执行仍受现有工具白名单和工作区路径限制。

## 6. 当前限制

- MAX_AGENT_STEPS 限制单次 chat 的模型调用轮数。
- MAX_REPAIR_ATTEMPTS 限制自主代码修复追加次数。
- MAX_TASK_REPLANS 限制任务动态重新规划次数。
- TaskStorage 使用本地 JSON，暂不支持多进程并发写同一任务。
- 已完成步骤以 Agent 正常返回为准，尚未自动验证预期结果。
