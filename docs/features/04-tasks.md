# 04 · 长任务如何拆分、改计划和断点续做

[学习地图](../README.md) · 下一篇 [验证和修复](05-repair.md)

**场景**　「修复空字符串导致的报错，并补回归测试。」如果程序在中途关闭，只看最后一句聊天记录，很难知道测试写了没有、哪些步骤需要重做。

## 从一句话得到可继续的任务

1. [Planner](../../src/mini_agent/planner.py) 让模型返回结构化计划。goal 保存总目标，steps 包含 1 至 8 步，每步写明 description 和 expected_result。程序检查格式后才能执行。
2. [任务管理器](../../src/mini_agent/task_manager.py) 管理步骤状态，[存储层](../../src/mini_agent/task_storage.py) 把任务按 ID 保存到 `data/tasks/`。每次状态变化都有记录，程序退出后仍可读取。
3. [Agent._execute_pending_task_steps](../../src/mini_agent/agent.py) 取出待执行步骤，结合项目材料和前面结果调用对话循环，交给验证器判断，再决定继续还是调整计划。

## 同一任务，两种意外

假设计划是 ① 找到空字符串报错的位置 → ② 改函数 → ③ 补测试。

- **第 2 步检查失败**　自动重规划把失败原因交给模型，保留已完成的第 1 步和历史记录，替换未完成部分。例如先补一个能复现问题的测试，再改函数。默认最多重新规划 2 次。
- **第 2 步运行时关机**　恢复时把遗留的 running 标成 interrupted，再把中断或失败步骤转回 pending。已完成的第 1 步跳过。用 `code-agent tasks` 找 ID，再用 `code-agent resume <task_id>` 继续，需要修改时重新授权。

**注意**　恢复的单位是步骤。若文件已写入而步骤尚未保存成功，重做前要核对磁盘上的差异。任务记录不能回滚文件。普通聊天记录也不能代替任务 ID。

**自测**　计划写着「正确处理空字符串」就能证明已修好吗？expected_result 表达预期，实际证据看 [验证记录](05-repair.md)。

**本地验证**　`.venv/bin/python -m unittest tests.test_planner tests.test_task_lifecycle tests.test_task_storage`。重点观察恢复前后哪些步骤编号和完成结果得以保留。
