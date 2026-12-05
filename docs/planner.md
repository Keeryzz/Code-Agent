
# Planner 模块学习笔记

对应源码：`src/mini_agent/planner.py`

## 1. 文件作用

Planner 将用户任务拆分为有顺序、可执行的步骤。

它只负责规划，不直接调用工具或修改文件。

## 2. 核心方法

### create_plan(user_input, project_context=None)

调用 LLM 生成初始计划。

本阶段新增 project_context 参数，使 Planner 可以参考真实项目的模块、类、函数和代码位置。

### replan_task()

根据已完成步骤、未完成步骤、失败原因和可选项目上下文重新制定计划。

已完成步骤不会再次安排。

### _request_and_validate()

统一处理模型调用、finish_reason 检查、JSON 解析和计划验证。

### _parse_plan_json()

解析模型返回的 JSON，并兼容 Markdown 代码围栏。

### _validate_plan()

检查 goal、steps、description 和 expected_result，并限制最多 8 个步骤。

## 3. Planner 与项目理解模块的关系

```text
用户任务
   ↓
CodebaseContext
   ↓
项目结构和代码检索结果
   ↓
Planner.create_plan()
   ↓
LLM 生成任务计划
   ↓
TaskManager
```

重新规划时，也可以把最新项目上下文提供给 Planner。

## 4. 涉及的 Python 知识

- JSON 序列化与反序列化
- 字典与列表
- 类型验证
- 可选参数
- 异常处理
- 字符串格式化

## 5. 当前局限

- 计划由 LLM 生成，不能保证每一步都完全合理。
- 最多支持 8 个步骤。
- 当前计划按顺序执行。
- 项目上下文只是静态分析线索，不能代替读取真实源代码。
