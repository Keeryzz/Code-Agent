
# Planner 模块学习笔记

对应源码：`src/mini_agent/planner.py`

## 1. 文件作用

Planner 将用户任务拆分为有顺序、可执行的步骤。

它只负责规划，不直接调用工具或修改文件。

## 2. 核心方法

### create_plan(user_input)

调用 LLM 生成初始计划，要求模型只返回 JSON，再由 Python 解析和验证。

### replan_task(user_request, current_task_state, failure_reason)

当 Agent 执行步骤发生异常时，根据原始目标、已完成步骤、未完成步骤和失败原因重新规划。

提示词明确要求 Planner 不要重新安排已经完成的步骤，只生成剩余工作的新计划。

### _request_and_validate()

统一调用 LLM、检查 finish_reason、提取模型文本并执行 JSON 解析和验证。

### _parse_plan_json()

解析 JSON，兼容模型返回 Markdown 代码围栏的情况。

### _validate_plan()

检查 goal、steps、description 和 expected_result 的结构，并限制最多 8 个步骤。

## 3. 重新规划的数据依据

Planner 收到的任务状态包括：

- 已完成步骤及执行结果；
- 失败或待执行步骤；
- 当前计划版本；
- 原始用户任务；
- 本次失败原因。

这些信息帮助 LLM 生成更贴合当前情况的新计划，而不是从头重复原任务。

## 4. 模块关系

```text
Agent
  ↓
Planner.create_plan()
  ↓
TaskManager 保存初始计划
  ↓
Agent 执行步骤
  ↓ 发生异常
Planner.replan_task()
  ↓
TaskManager.apply_replan()
  ↓
Agent 执行新计划中的剩余步骤
```

## 5. 关键 Python 知识

- JSON 序列化和反序列化。
- dict、list 和列表推导。
- 静态方法 @staticmethod。
- 类型验证和异常链 raise ... from exc。
- 将结构化状态序列化到提示词中。

## 6. 当前局限

动态重新规划目前由 Agent 步骤执行抛出异常触发。

如果工具返回的是普通错误文本，而 LLM 最终仍正常返回文本，Agent 可能把该步骤记录为完成。

因此后续 Test Manager 和结果验证阶段需要进一步判断步骤的预期结果是否真的达成。
