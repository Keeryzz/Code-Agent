# planner.py：任务规划模块

## 1. 模块定位

`Planner` 将用户提出的复杂开发需求转换为结构化任务计划。它负责“想清楚要做什么、先做什么、每一步预期得到什么”，不直接读写项目文件，也不执行 Shell 命令。真正执行步骤的是 `Agent`，任务状态由 `TaskManager` 管理。

Planner 使用 LLM 生成 JSON，再由本地 Python 代码解析和验证。这样可以把模型较自由的自然语言输出，转换成 Agent 后续可以稳定执行的数据结构。

## 2. 主要配置

`MAX_PLAN_STEPS = 8` 限制单个计划的步骤数量，避免模型一次生成过长计划。计划必须包含有效的 `goal` 和非空 `steps`，每个步骤都必须有 `description` 与 `expected_result`。

`PLANNER_SYSTEM_PROMPT` 规定 Planner 的职责：只规划、不执行；步骤按依赖排序；不得虚构操作结果；不得要求读取密钥或敏感文件；只输出 JSON。

## 3. `Planner.create_plan()`

### 输入

- `user_input`：用户任务描述，必填。
- `project_context`：可选的静态项目分析和代码搜索上下文，用于定位可能相关的模块。
- `project_instructions`：可选的 `AGENTS.md` 内容，用于让计划符合项目约定。

### 执行逻辑

1. 验证用户任务是非空字符串。
2. 创建用户消息，放入原始任务。
3. 如果存在项目指令，将其作为项目参考信息附加；明确说明它不能覆盖系统安全规则、用户要求或工具权限。
4. 如果存在项目上下文，将其作为定位线索附加。
5. 调用 `_request_and_validate()` 获取并验证模型计划。

### 输出

返回规范化字典：

```python
{
    "goal": "总体目标",
    "steps": [
        {
            "description": "执行内容",
            "expected_result": "预期结果"
        }
    ]
}
```

## 4. `Planner.replan_task()`

当某一步失败时，Agent 会把原始任务、当前任务状态、失败原因、项目上下文和项目指令传给 `replan_task()`。

Planner 会把已完成步骤及其结果、未完成步骤及其错误分别整理出来，并要求模型只规划剩余工作，避免重复安排已完成步骤。项目指令同样只作为参考，不会获得任何额外工具权限。

## 5. 统一解析与验证

### `_request_and_validate(messages)`

负责调用 `call_llm()`，检查模型是否正常结束、消息结构和文本内容是否有效，然后调用 JSON 解析与计划验证。

### `_parse_plan_json(content)`

兼容模型返回的 Markdown 代码围栏，也能从带有少量前后说明的文本中提取 JSON 对象。最终使用 `json.loads()` 解析；格式错误时抛出带原因的 `RuntimeError`。

### `_validate_plan(plan)`

在本地强制检查：

- `goal` 是非空字符串。
- `steps` 是非空列表。
- 步骤数不超过 `MAX_PLAN_STEPS`。
- 每个步骤都是字典。
- 每个步骤都包含非空 `description` 和 `expected_result`。

验证后会去掉首尾空白，并只返回 Agent 需要的字段。模型输出不能直接作为可信执行数据。

## 6. 模块协作关系

```text
Agent.plan_and_execute()
    ├── ProjectInstructions.load()  -> project_instructions
    ├── CodebaseContext.build_context() -> project_context
    └── Planner.create_plan()
            └── call_llm()
                    └── _parse_plan_json()
                            └── _validate_plan()

Agent 执行失败
    └── Planner.replan_task()
            └── call_llm() -> JSON 解析 -> 计划验证
```

Planner 不持有文件写入工具，也不决定用户是否授权。它只返回计划，Agent 根据计划执行，ToolRegistry 和 tools 模块继续负责权限与路径安全。

## 7. Agent 原理与 Python 知识

- **Plan-and-Execute**：先规划，再逐步执行；比让模型一次性完成复杂任务更容易跟踪进度和处理失败。
- **Replanning**：执行失败后根据已完成步骤和错误重新规划，而不是盲目重跑整个任务。
- **结构化输出**：用 JSON 作为模型与程序之间的数据契约。
- **防御式校验**：LLM 输出属于外部输入，必须在本地验证类型、字段和数量。
- `dict[str, Any]`：表示字典的键为字符串，值类型不固定。
- `json.loads()`：把 JSON 文本转换为 Python 对象；`json.dumps()` 则用于把状态数据序列化为文本。

## 8. 测试

```bash
PYTHONPATH=src python -m unittest tests.test_planner -v
```

测试覆盖 JSON 解析、上下文传递、项目指令传递、重新规划上下文、空任务和非法计划拒绝。

## 9. 当前限制

- Planner 的计划质量仍依赖 LLM；本地验证只能保证结构正确，不能证明计划一定合理。
- `project_context` 是导航线索，不是完整代码；执行 Agent 仍需读取目标文件。
- `project_instructions` 是项目参考文本，不是权限系统。真正的安全限制由 Agent 系统提示、ToolRegistry 和 tools.py 共同执行。
