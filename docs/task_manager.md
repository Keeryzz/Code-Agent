
# Task Manager 模块学习笔记

对应源码：`src/mini_agent/task_manager.py`

## 1. 文件作用

Task Manager 是任务状态管理模块。

它负责记录 Agent 执行计划时，整个任务和每个步骤的当前状态。

Planner 只负责生成计划，Task Manager 负责记录执行进度，Agent 负责执行步骤。

## 2. 为什么需要 Task Manager？

只有 Planner 时，系统可以生成任务计划，但无法方便地记录：

- 哪些步骤还没有开始？
- 当前执行的是哪一步？
- 哪些步骤已经完成？
- 哪些步骤执行失败？
- 整个任务最终处于什么状态？

Task Manager 解决的就是这些问题。

## 3. 任务状态

整个任务有四种状态：

| 状态 | 含义 |
|---|---|
| planned | 已生成计划，尚未执行 |
| running | 任务正在执行 |
| completed | 所有步骤均已完成交互 |
| failed | 执行过程中发生失败 |

单个步骤有四种状态：

| 状态 | 含义 |
|---|---|
| pending | 等待执行 |
| running | 正在执行 |
| completed | Agent 已返回执行结果 |
| failed | 执行出现异常 |

## 4. 核心类和方法

### TaskManager

任务状态管理器。

内部通过 `_task_state` 保存当前任务状态。

### create_task()

根据 Planner 生成的计划初始化任务。

所有步骤初始状态都是 pending。

### start_step()

开始执行某一步，将状态修改为 running。

### complete_step()

当前步骤正常返回结果后，将状态修改为 completed，并更新完成数量。

### fail_step()

当前步骤发生异常时，将状态修改为 failed，并记录错误信息。

### get_state()

返回当前任务状态的独立副本，防止外部代码直接修改内部数据。

## 5. 状态变化过程

```text
任务创建
   ↓
planned
   ↓
步骤启动
   ↓
running
   ↓
执行结果正常返回？
   ├── 是：completed
   └── 否：failed
```

整个任务只有在所有步骤完成后，才会进入 completed 状态。

只要某一步执行失败，整个任务就进入 failed 状态。

## 6. 与其他模块的关系

```text
用户任务
   ↓
Planner
   ↓
生成结构化计划
   ↓
Agent.plan_and_execute()
   ├── TaskManager.create_task()
   ├── TaskManager.start_step()
   ├── chat()
   │      ↓
   │   ToolRegistry
   │      ↓
   │     Tools
   ├── TaskManager.complete_step()
   └── TaskManager.fail_step()
          ↓
       最终任务状态
```

## 7. 涉及的 Python 知识

- 类和实例属性
- 字典与列表
- deepcopy 深拷贝
- 状态判断
- 异常处理
- 类型检查
- 列表推导和生成式统计

## 8. 当前局限性

- 当前只保存最近一次任务的状态。
- 状态只保存在 Python 对象内存中，程序退出后不会保留。
- 任务失败后会停止后续步骤。
- completed 代表 Agent 正常返回结果，不代表结果一定符合预期。
- 当前不支持暂停、恢复或人工修改任务状态。

后续可以增加任务持久化、断点恢复和动态任务调整能力。
