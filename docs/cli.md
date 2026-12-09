# cli.py：命令行入口模块

## 1. 模块定位

`cli.py` 把现有 Agent 能力包装成用户可以直接运行的命令。它本身不实现规划、工具调用或任务状态机，而是负责解析命令行参数、检查配置、创建 Agent，并把参数传给已有方法。

新增 CLI 的价值是：不用每次手动编写 Python 启动代码，就可以分析项目、执行任务、查看历史任务或恢复任务。后续 Web 后端也会复用相同的 Agent 能力，而不是复制一套 Agent 实现。

## 2. 当前命令

| 命令 | 作用 | 是否需要 API Key |
|---|---|---|
| `code-agent` | 显示帮助 | 否 |
| `code-agent --version` | 显示版本 | 否 |
| `code-agent chat` | 进入多轮交互对话 | 是 |
| `code-agent analyze` | 分析项目结构 | 否 |
| `code-agent tasks` | 列出已保存任务 | 否 |
| `code-agent run "任务"` | 规划并执行任务 | 是 |
| `code-agent resume <task_id>` | 恢复历史任务 | 是 |
| `code-agent repair "任务"` | 修改、检查并尝试修复 | 是 |

任何可能修改文件的命令默认都不授予写权限。必须显式添加 `--allow-file-writes`，这会把用户授权传递给现有 Agent / ToolRegistry。它不是绕过路径限制或命令白名单的开关。

## 3. 关键函数

### `_build_parser()`

使用 Python 标准库 `argparse` 定义子命令和参数。参数解析与实际执行分开，便于测试，也便于以后增加 Web 启动命令。

### `_run_command(args)`

根据命令分派到现有 Agent 方法：

- `chat` → `Agent.chat()`
- `analyze` → `Agent.analyze_project()`
- `run` → `Agent.plan_and_execute()`
- `tasks` → `Agent.list_tasks()`
- `resume` → `Agent.resume_task()`
- `repair` → `Agent.repair_code()`

### `_create_agent()`

延迟导入 `Agent`，确保先加载 `.env` 配置。现有 `llm.py` 在导入时读取 API 环境变量，因此导入顺序会影响配置是否生效。

### `main(argv=None)`

统一入口。`argv` 可由测试传入模拟参数；实际执行时默认读取终端命令行参数。错误会转换为简洁提示和非零退出码。

## 4. 执行关系

```text
终端命令
   │
   ▼
main() / argparse
   │
   ▼
load_config() ── require_api_key()（仅模型命令）
   │
   ▼
_create_agent()
   │
   ├── Agent.chat()
   ├── Agent.plan_and_execute()
   ├── Agent.resume_task()
   ├── Agent.repair_code()
   ├── Agent.analyze_project()
   └── Agent.list_tasks()
```

CLI 不重新实现 Agent Loop、Planner 或工具权限逻辑。它只把终端参数转换成已有方法调用。

## 5. Python 知识

- `argparse`：标准库命令行参数解析。
- `Sequence[str] | None`：允许测试传入参数列表，也允许真实命令行启动。
- 延迟导入：把 `Agent` 的导入放在配置加载之后，解决模块导入时读取环境变量的问题。
- `try/except`：将可预期错误转换为用户可读信息。
- `if __name__ == "__main__"`：支持 `python -m mini_agent.cli`。

## 6. 测试

```bash
PYTHONPATH=src python -m unittest tests.test_cli -v
```

测试覆盖帮助入口、项目分析、任务执行时默认无写权限、显式授权、以及无需 API Key 的任务列表命令。

## 7. 当前限制

- 当前 CLI 使用现有 Agent 默认的项目根目录；尚未支持通过命令参数任意切换工作区。这是有意保留的安全边界，不能仅靠增加 `--workspace` 参数就允许工具访问任意路径。
- 交互式对话的历史保存在当前进程内；退出后不会自动保存聊天记录。任务状态仍由 TaskStorage 持久化。
- Web 接口将在后续阶段建立在相同 Agent 逻辑之上。
