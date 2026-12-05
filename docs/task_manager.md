
# Task Manager 模块学习笔记

对应源码：`src/mini_agent/task_manager.py`

## 1. 文件作用

TaskManager 管理任务及其步骤的执行状态。

它从 Planner 接收结构化计划，创建步骤状态，并在每次状态变化后调用 TaskStorage 保存数据。

## 2. 任务状态

整个任务状态：

| 状态 | 含义 |
|---|---|
| planned | 已创建，等待执行或恢复后等待执行 |
| running | 正在执行，或步骤之间仍有待执行工作 |
| completed | 所有步骤均已返回执行结果 |
| failed | 步骤失败且未能重新规划 |
| interrupted | 重新加载时发现此前进程中断 |

单个步骤状态：

| 状态 | 含义 |
|---|---|
| pending | 待执行 |
| running | 正在执行 |
| completed | Agent 正常返回结果 |
| failed | 执行抛出异常 |
| interrupted | 程序退出时该步骤仍处于执行状态 |

## 3. 核心方法

### create_task(plan, user_request="")

生成 UUID 任务 ID，初始化任务元数据、计划版本、任务状态、步骤状态和时间戳，然后立即保存到 TaskStorage。

### start_step(step_number)

将指定步骤改为 running，记录 current_step 并保存。

它会检查当前是否已有步骤执行，以及前面的步骤是否已经完成。

### complete_step(step_number, result)

保存 Agent 返回的结果，将步骤改为 completed，重新统计完成数量。

如果所有步骤完成，任务进入 completed；否则任务仍处于 running。

### fail_step(step_number, error)

将当前步骤标记为 failed，保存错误信息并将任务标记为 failed。

### load_task(task_id)

从 TaskStorage 读取历史状态。

如果发现任务处于 running，或者有步骤仍处于 running，就将该步骤改为 interrupted，并记录中断事件。

### prepare_resume()

将 failed 或 interrupted 步骤重新设置为 pending，同时设置 resume_check_required=True。

这表示恢复后 Agent 必须先检查实际文件状态，再决定是否需要重复执行。

### apply_replan(new_plan, reason)

保存旧计划中未完成的步骤作为重新规划历史；保留已经完成的步骤；用新计划替换失败和待执行步骤，并递增 plan_version。

### get_state() / list_tasks()

分别读取当前任务状态和本地历史任务摘要。

get_state() 返回深拷贝，避免外部代码直接改动内部状态。

## 4. 为什么要每次状态变化都保存？

例如 start_step() 刚把步骤改为 running，任务就会立刻写入 JSON。

假设此时进程意外退出，下一次加载任务时，TaskManager 能发现这一步当时没有结束，而不是错误地把它当成尚未开始。

同样，完成或失败时也立即保存，减少进程中断造成的状态丢失。

## 5. 状态机与恢复

```text
pending → running → completed
                  ↘ failed
                  ↘ interrupted

failed / interrupted
        ↓ prepare_resume()
pending（要求先检查现场）
```

状态转换由 TaskManager 的方法统一控制，不允许未启动的步骤直接变成 completed。

## 6. 关键 Python 知识

- uuid.uuid4().hex：唯一任务和步骤 ID。
- datetime 与时区：记录 UTC 时间戳。
- deepcopy()：返回不与内部状态共享引用的数据副本。
- sum()：统计已经完成的步骤。
- 列表推导：筛选已完成和未完成步骤。
- 异常处理：拒绝非法状态转换。

## 7. 当前局限

状态保存在本地 JSON 中，面向单进程使用；不支持多个 Agent 进程同时写同一个任务。

中断步骤恢复时只能要求 LLM 检查现场，不能自动证明外部副作用是否已经完成。

completed 表示 Agent 正常返回结果，不代表预期结果已经独立验证。
