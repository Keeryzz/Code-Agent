# agent.py：Code Agent 核心执行模块

## 1. 模块定位

`Agent` 是 Code Agent 的协调中心，负责接收用户任务、组织上下文、调用 LLM、执行工具、运行修复循环，以及管理持久化任务。它本身不直接实现文件读写细节，而是把具体工作交给专门模块。

从整体上看，Agent 把多个部件连接成一个循环：

```text
用户任务
  -> Agent 组织消息和项目上下文
  -> LLM 判断是否需要调用工具
  -> ToolRegistry 检查工具和权限
  -> tools.py 执行具体操作
  -> 工具结果返回 LLM
  -> Agent 继续循环，直到得到最终回答
```

复杂任务还会先经过 Planner 拆解，再由 TaskManager 保存每一步状态。

## 2. 主要配置

| 常量 | 当前值 | 作用 |
|---|---:|---|
| `MAX_HISTORY_TURNS` | 15 | 普通对话保留最近 15 个完整用户轮次 |
| `MAX_AGENT_STEPS` | 20 | 一次 Agent Loop 最多进行 20 轮模型交互 |
| `MAX_REPAIR_ATTEMPTS` | 3 | 自主修复最多追加尝试 3 次 |
| `MAX_TASK_REPLANS` | 2 | 持久化任务最多动态重新规划 2 次 |

这些限制分别控制上下文长度、Agent 循环次数和失败恢复次数，避免无限运行。

## 3. 初始化与模块关系

`Agent.__init__()` 创建并保存：

- `ToolRegistry`：管理工具定义、工具查找和写入授权。
- `Planner`：把复杂任务转成步骤计划。
- `TaskManager`：维护任务和步骤状态。
- `TaskStorage`：由 TaskManager 使用，负责任务持久化。
- `ProjectAnalyzer`：扫描项目结构并解析 Python 模块。
- `CodeSearch`：按文本或 AST 符号搜索代码。
- `CodebaseContext`：把项目结构和搜索命中整理成有限长度的上下文。

Agent 还维护 `self.messages`，其中第一条是系统提示，后续保存对话消息。

## 4. 项目理解接口

- `analyze_project()`：返回项目文件、模块、类、函数、导入关系和解析错误等静态分析结果。
- `search_code(query, path, max_results)`：查找文本内容。
- `search_symbols(name, path, max_results)`：通过 AST 查找类、函数和方法定义。
- `build_code_context(query, max_chars, max_results)`：为当前任务生成有限长度的项目导航上下文。
- `load_project_instructions()`：使用 `ProjectInstructions` 加载项目中的 `AGENTS.md`。

项目上下文和搜索结果只帮助定位代码，不代替读取目标文件。Agent 的系统规则仍要求修改前调用 `read_file` 检查真实内容。

## 5. 项目指令如何进入 Agent

阶段二新增 `ProjectInstructions` 的接入：

1. `plan_and_execute()` 加载项目指令，并传给 `Planner.create_plan()`。
2. 每个任务步骤开始前重新加载指令，并把它写入当前步骤提示。
3. `_build_context_messages()` 在每次普通 Agent Loop 请求中，把指令放入系统消息的独立区块。
4. 动态重新规划时，也会把最新项目指令传给 `Planner.replan_task()`。

指令内容被明确标记为项目参考信息。它不能覆盖系统规则、用户要求或程序权限。即使 `AGENTS.md` 要求读取密钥或修改受保护文件，也不能绕过 `tools.py` 的路径检查和 `ToolRegistry` 的授权检查。

## 6. 上下文管理

### `_get_recent_turn_messages()`

按 `role == "user"` 划分完整对话轮次，再保留最近 `MAX_HISTORY_TURNS` 轮。这样不会只保留某条 assistant 消息，却丢失它所属的用户问题。

### `_build_context_messages(allow_file_writes)`

复制系统提示，附加项目指令和本次权限说明，再组合最近对话。`allow_file_writes` 为 False 时，明确告知模型禁止写文件；为 True 时也只允许围绕用户明确提出的任务修改相关文件。

### `_trim_history()`

在一次正常回答结束后裁剪历史，保留系统提示和最近完整轮次。

## 7. 普通 Agent Loop：`chat()`

`chat(user_input, allow_file_writes=False)` 是普通任务执行入口。

主要步骤：

1. 检查用户输入和授权参数。
2. 把用户消息加入历史。
3. 调用 `call_llm()`，同时提供工具定义。
4. 如果模型返回 `tool_calls`，逐个交给 `ToolRegistry.execute()`。
5. 将每个工具结果作为 `role="tool"` 消息追加到历史。
6. 继续请求模型，让模型根据工具结果决定下一步。
7. 模型正常返回文本后裁剪历史并返回。
8. 达到 `MAX_AGENT_STEPS` 仍未完成时抛出异常。

这是典型的 Tool Calling Agent Loop。工具调用不是模型直接执行 Python，而是模型提出结构化请求，由本地程序检查后执行。

发生异常时，`chat()` 会删除本次请求新增的消息，避免半截工具调用污染后续对话。

## 8. 自主修复：`repair_code()`

自主修复要求 `allow_file_writes=True`。初次调用 `chat()` 完成修改后，`_run_repair_checks()` 执行固定检查命令：编译检查和单元测试。

如果检查失败，`_build_repair_prompt()` 把命令、状态和输出交给模型，Agent 再调用 `chat()` 进行追加修复，直到检查通过或达到次数上限。

`_all_checks_passed()` 只有在检查列表非空且每项均成功时才返回 True。最终报告区分“检查命令通过”和“人工验收”，不会把自动检查等同于业务正确性。

## 9. 持久化任务与动态重新规划

### `plan_and_execute()`

1. 验证任务和参数。
2. 调用 `build_code_context()` 获取项目上下文。
3. 调用 `load_project_instructions()` 获取 AGENTS.md。
4. 把上下文和指令交给 Planner 生成计划。
5. 使用 TaskManager 创建并保存任务。
6. 调用 `_execute_pending_task_steps()` 执行待处理步骤。

### `_build_task_step_prompt()`

把原始任务、总体目标、计划版本、当前步骤、预期结果、恢复提示、项目指令和代码上下文组合成当前步骤提示。这样每次模型请求都清楚自己只负责哪一步。

### `_execute_pending_task_steps()`

循环寻找 `pending` 步骤，将其标记为运行中；重新构建项目上下文和项目指令；调用 `chat()` 执行；成功后记录结果。若抛出异常，则记录失败原因，并在允许的次数内调用 `Planner.replan_task()` 生成剩余计划。

### `resume_task()`

从 TaskStorage 加载任务。若任务已完成则直接返回报告；否则先由 TaskManager 准备恢复，把中断步骤恢复为待处理状态，再执行未完成工作。恢复提示要求 Agent 先检查当前项目现场，避免重复执行已经生效的操作。

### `_format_task_report()`

根据任务状态、步骤结果和重新规划记录生成报告。报告会区分步骤记录状态和独立验证结果，避免把模型正常返回误报为测试已通过。

## 10. 输入、输出与异常

| 接口 | 主要输入 | 主要输出 |
|---|---|---|
| `chat()` | 用户文本、写入授权 | 模型最终回答文本 |
| `repair_code()` | 修复任务、写入授权、修复次数 | 修复过程和检查结果报告 |
| `plan_and_execute()` | 复杂任务、写入授权、重新规划上限 | 持久化任务报告 |
| `resume_task()` | 任务 ID、写入授权 | 恢复后的任务报告 |
| `load_project_instructions()` | 无显式参数，使用当前项目根目录 | AGENTS.md 合并文本 |

参数错误会抛出 `TypeError` 或 `ValueError`；工具失败会通过工具结果反馈给模型；任务步骤异常会被记录到任务状态，并可能触发重新规划。

## 11. 重要 Agent 原理和 Python 知识

- **ReAct / Tool Calling**：模型在思考后提出工具调用，本地执行并把观察结果交回模型。
- **Plan-and-Execute**：先拆解任务，再逐步执行，便于保存进度和失败恢复。
- **Context Management**：控制历史轮次和上下文大小，降低无关历史对模型的干扰。
- **Human-in-the-loop**：文件写入授权由调用方明确传入，不由 LLM 自己决定。
- **Dependency Injection**：TaskStorage 可在 Agent 初始化时注入，测试可使用临时存储目录。
- `try/except`：把工具或步骤异常转为可记录、可恢复的状态。
- `list/dict`：消息和任务状态使用字典列表表达，便于 JSON 持久化。

## 12. 测试

完整测试：

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

与 Agent 相关的测试：

```bash
PYTHONPATH=src python -m unittest tests.test_agent_project_context tests.test_agent_repair tests.test_task_lifecycle -v
```

测试重点包括上下文传递、项目指令传递、工具循环、写入授权、修复循环、任务持久化、动态重新规划和中断恢复。

## 13. 当前限制

- Agent 的决策质量仍依赖 LLM，工具权限和本地验证负责限制其可执行范围。
- 项目指令目前以项目级集合方式加载，尚未按当前目标文件精确筛选祖先目录规则。
- 工具命令白名单较保守，尚不能运行任意开发命令。
- 任务步骤标记为 completed 只代表执行 Agent 返回了结果，不自动代表功能已经通过独立验收。
