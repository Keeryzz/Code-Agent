
# Code Agent

这是我的一个从零开始构建的轻量级 Code Agent 项目。

本项目以学习 AI Agent 的内部运行机制为主要目标，通过 Python 逐步实现一个具备工具调用、代码执行和任务处理能力的 Coding Agent。核心意义是想记录我的agent学习之路，找到自己更多问题。     ————2026年11月30日



## 当前功能

- DeepSeek Chat Completions API 调用、超时和有限网络重试
- 多轮对话与 Agent Loop
- Tool Calling 和工具注册
- 项目结构分析、AST 符号搜索和代码上下文构建
- 从项目 `AGENTS.md` 加载项目级开发约定
- 文件读取、搜索、写入授权、修改前备份、Diff 和恢复
- 固定命令白名单、命令超时和输出长度限制
- Planner、任务状态管理、JSON 持久化、失败重规划和任务恢复
- CLI：交互对话、项目分析、任务执行、任务列表、任务恢复和自动修复
- 本机 Web：普通对话、Coding Task、历史任务、任务详情和任务恢复

## 环境要求

- Python 3.10 或更高版本
- DeepSeek API Key（仅执行需要模型的命令时需要）
- Linux / WSL / macOS 等支持 Python 虚拟环境的系统

## 安装

在项目根目录执行：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
[ -f .env ] || cp .env.example .env
```

编辑 `.env`，配置：

```dotenv
DEEPSEEK_API_KEY=你的_API_Key
```

不要将 `.env` 或 API Key 提交到 Git。

## CLI 使用

安装后可以使用 `code-agent` 命令：

```bash
code-agent --help
code-agent --version

# 分析当前项目
code-agent analyze
code-agent analyze --json

# 普通对话
code-agent chat

# 创建并执行任务
code-agent run "分析项目中登录模块的实现"

# 需要修改文件时，必须显式授权
code-agent run "修复登录模块中的错误" --allow-file-writes

# 查看任务历史
code-agent tasks

# 恢复历史任务
code-agent resume <task_id> --allow-file-writes

# 自动修复任务
code-agent repair "修复当前项目测试失败的问题" --allow-file-writes
```

所有命令默认不允许 Agent 修改项目文件。只有明确添加 `--allow-file-writes` 才会授予本次命令写入权限；路径保护、敏感文件限制和命令白名单仍然生效。

如果不想安装命令入口，也可以在项目根目录使用源码运行：

```bash
PYTHONPATH=src python -m mini_agent --help
```

## Web 界面

启动本机 Web 服务：

```bash
source .venv/bin/activate
PYTHONPATH=src python -m mini_agent.web.app
```

浏览器访问：

- Web 界面：<http://127.0.0.1:8000>
- 健康检查：<http://127.0.0.1:8000/api/health>
- API 文档：<http://127.0.0.1:8000/docs>

Web 界面支持普通对话、创建 Coding Task、查看历史任务、查看任务详情和恢复未完成任务。文件写入授权默认关闭；只有明确勾选或通过 API 请求传入授权时，Agent 才会获得本次操作的写入权限。

当前 Web 版本采用同步 HTTP 请求，不提供实时流式进度。服务内部使用单个 Agent 实例并串行处理 Agent 操作。

## 配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 无 | DeepSeek API 密钥 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | API 地址 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 模型名称 |
| `DEEPSEEK_TIMEOUT` | `120` | 模型请求超时秒数 |
| `CODE_AGENT_TASKS_DIR` | `data/tasks` | 任务记录保存目录 |
| `CODE_AGENT_LOG_LEVEL` | `INFO` | 日志级别 |

更多安装、发布检查和安全边界说明见 [`docs/deployment.md`](docs/deployment.md)。

## 测试

```bash
python -m compileall -q src tests
PYTHONPATH=src python -m unittest discover -s tests -v
node --check src/mini_agent/web/static/app.js
```

测试覆盖 Agent、Planner、工具安全、任务持久化、CLI、Web API、完整 Web 任务生命周期和安装包静态资源。

## 项目结构

```text
src/mini_agent/          Agent、Planner、工具、配置和 CLI
src/mini_agent/web/      FastAPI 后端和 Web 静态资源
  static/                index.html、styles.css、app.js
tests/                   自动化测试
docs/                    核心模块与部署说明
data/tasks/              本地任务记录（不提交 Git）
.code_agent_backups/     文件修改备份（不提交 Git）
```

核心 Python 模块在 `docs/` 中有对应说明，介绍模块职责、关键逻辑、输入输出、模块关系、Agent 原理、Python 知识和测试方法。

## 安全边界

- Web 服务默认只监听 `127.0.0.1`，当前没有用户认证，不应暴露到公网或不可信网络。
- 文件写入默认关闭，写入和恢复需要显式授权。
- 文件工具限制在项目工作目录内，并排除 `.env`、密钥文件和指定忽略目录。
- 命令执行采用固定白名单，不通过 Shell 执行任意命令。
- 任务记录和备份保存在本地，可能包含任务描述、执行结果或代码内容，应妥善保护。

详细说明见 [`docs/deployment.md`](docs/deployment.md)。

## 开发范围

当前版本聚焦于一个可在本机使用的单 Agent Coding Agent。Multi-Agent、Reflection、并行执行、用户认证、后台任务队列和实时流式输出暂不属于当前版本范围。


### 检查模型上下文

在项目根目录执行以下命令，仅为当前进程开启调试。正常使用时默认关闭。

```bash
CODE_AGENT_CONTEXT_DEBUG=1 .venv/bin/code-agent chat
```

每次调用模型前，终端标准错误流显示消息顺序、角色、工具调用次数及各类字符数。Web 模式下在服务端查看。总数包含消息正文、工具调用和工具定义的紧凑 JSON 字符数，不含消息外层字段，不等于计费 Token。项目指令已包含在 system 中。

“重复正文”表示非空消息正文完全相同。“重复项目指令”表示系统消息中的完整项目规范再次出现。序号从 0 开始。检查只提示位置，不删除消息。相同的工具结果可能是有意复查。
