
# Code Agent

这是我的一个从零开始构建的轻量级 Code Agent 项目。

本项目以学习 AI Agent 的内部运行机制为主要目标，通过 Python 逐步实现一个具备工具调用、代码执行和任务处理能力的 Coding Agent。核心意义是想记录我的agent学习之路，找到自己更多问题。     ————2026年11月30日


## 当前能力

- DeepSeek Chat Completions API 调用与有限网络重试
- 多轮对话、上下文管理和 Agent Loop
- Tool Calling 与工具注册
- 文件读取、搜索、写入授权、备份、Diff 和恢复
- 命令白名单
- Planner、任务状态管理、JSON 持久化、失败重规划和任务恢复
- ProjectAnalyzer、AST 符号搜索和项目上下文构建
- 从项目 `AGENTS.md` 加载项目级开发约定
- CLI：交互对话、项目分析、任务执行、任务列表、任务恢复和自动修复

## 环境要求

- Python 3.10 或更高版本
- DeepSeek API Key（仅执行需要模型的命令时需要）

## 安装（WSL / Linux）

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
cp .env.example .env
```

编辑 `.env`，配置 `DEEPSEEK_API_KEY`。不要把 `.env` 提交到 Git。

## CLI 使用

```bash
code-agent --help
code-agent --version
code-agent analyze
code-agent analyze --json
code-agent tasks
code-agent chat
code-agent run "分析项目中登录模块的实现"
code-agent run "修复登录模块中的错误" --allow-file-writes
code-agent resume <task_id> --allow-file-writes
code-agent repair "修复当前项目测试失败的问题" --allow-file-writes
```

所有命令默认不允许 Agent 修改项目文件。只有明确添加 `--allow-file-writes` 才会授予本次命令写入权限；既有路径保护、敏感文件限制和命令白名单仍然生效。

也可以不安装命令入口，直接运行：

```bash
PYTHONPATH=src python -m mini_agent --help
```

## 配置项

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 无 | API 密钥 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | API 地址 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 模型名称 |
| `DEEPSEEK_TIMEOUT` | `120` | 请求超时秒数 |
| `CODE_AGENT_TASKS_DIR` | `data/tasks` | 任务数据目录 |
| `CODE_AGENT_LOG_LEVEL` | `INFO` | 日志级别 |

## 测试

```bash
python -m compileall -q src tests
PYTHONPATH=src python -m unittest discover -s tests -v
```

## 项目结构

```text
src/mini_agent/   Agent、Planner、工具、配置和 CLI
tests/            自动化测试
docs/             各核心模块的完整说明文档
data/tasks/        本地任务记录（不提交 Git）
```

每个核心 Python 模块都在 `docs/` 中有对应说明，介绍模块职责、关键逻辑、输入输出、模块关系、Agent 原理、Python 知识和测试方法。

## 开发路线

当前优先完善 CLI 与本机 Web 接入。Web 第一版计划仅监听 `127.0.0.1`，复用现有 Agent，不另起一套任务执行逻辑。Multi-Agent、Reflection 和并行执行暂不纳入当前版本。
