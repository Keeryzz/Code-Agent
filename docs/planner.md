
# Planner 模块学习笔记

对应源码：`src/mini_agent/planner.py`

## 1. 文件作用

Planner 是 Code Agent 的任务规划模块。

它负责理解用户提出的复杂任务，将任务拆分为多个有顺序、可执行的步骤。

Planner 只负责规划，不直接调用工具，不修改项目文件。

## 2. 核心功能

- 接收用户的原始任务
- 调用 LLM 分析任务
- 生成结构化 JSON 计划
- 解析模型返回的 JSON
- 验证计划是否合法
- 限制最大计划步骤数量

## 3. 核心函数

### create_plan()

Planner 的主要入口。

接收用户任务，构造规划提示词，调用 LLM，并返回经过验证的计划。

### _parse_plan_json()

负责解析 LLM 返回的 JSON。

兼容模型返回 Markdown 代码围栏的情况。

### _validate_plan()

检查计划结构是否完整。

主要检查：

- goal 是否有效
- steps 是否为非空列表
- 步骤数量是否超过上限
- 每个步骤是否包含 description
- 每个步骤是否包含 expected_result

## 4. 计划的数据结构

```python
{
    "goal": "任务总体目标",
    "steps": [
        {
            "description": "当前步骤要做什么",
            "expected_result": "预期结果"
        }
    ]
}
```

goal 表示任务的总体目标。

steps 表示任务拆分后的具体步骤。

description 是步骤描述。

expected_result 是执行该步骤后预期得到的结果。

## 5. Planner 与 Agent 的关系

Planner 负责生成计划。

Agent 负责按照计划执行。

```text
用户任务
    ↓
Agent.plan_and_execute()
    ↓
Planner.create_plan()
    ↓
LLM 生成 JSON 计划
    ↓
Python 解析并验证计划
    ↓
Agent 遍历 steps
    ↓
chat() 执行当前步骤
    ↓
ToolRegistry
    ↓
Tools
    ↓
汇总执行反馈
```

## 6. 涉及的 Python 知识

- 类与对象
- 模块导入
- JSON 序列化与反序列化
- 字典和列表
- enumerate()
- 类型检查
- 异常处理
- Mock 单元测试

## 7. 当前局限性

- 计划由 LLM 生成，不能保证每一步都完全合理。
- 当前最多支持 8 个步骤。
- 当前按照固定顺序执行，不支持动态调整步骤。
- 某一步发生异常后会停止，不会自动重新规划。
- 当前执行反馈仅表示 Agent 返回了结果，不代表预期结果已经被独立验证。
