
# Code Agent

[按功能复习项目 · 11 篇学习笔记](docs/README.md)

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
docs/                    功能学习笔记、旧版模块与部署说明
data/tasks/              本地任务记录（不提交 Git）
.code_agent_backups/     文件修改备份（不提交 Git）
```

[功能学习地图](docs/README.md) 按实际场景串起 Agent 的执行流程、源码入口和测试方法，文末保留旧版模块笔记索引。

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

## 执行模式与本地工作台

在项目根目录启动单进程服务：

```bash
.venv/bin/python -m uvicorn mini_agent.web.app:app --host 127.0.0.1 --port 8000
```

浏览器打开 http://127.0.0.1:8000 。服务仅供本机单用户使用，无登录或用户隔离。请勿开放到公网。CLI 也可以用以下命令：

```bash
.venv/bin/code-agent auto "如何理解工具注册逻辑？"
.venv/bin/code-agent auto "分步检查项目的测试覆盖"
.venv/bin/code-agent auto "修复失败的测试" --allow-file-writes
```

- 自动选择使用关键词规则。疑问、分析类请求优先走对话，明确的开发任务走规划，明确修复且开启写入时进入修复流程。也可手动选模式。自动选择不会增加权限。
- 对话与修复共享会话历史。新规划使用独立任务，请在任务描述中写全要求。失败任务可在历史详情中恢复。页面支持搜索、删除、复制回答、查看最近一次执行记录。删除历史不会撤销文件变更，也不会清除独立的本地轨迹。
- Web 开启逐次审批后可预览写入或恢复差异，允许或拒绝本次操作。五分钟未操作会结束执行。刷新同一标签页可重新连接。停止请求在下一次执行检查时生效，无法撤回已执行的操作或强制中断正在进行的网络请求及命令。
- CLI 开启写入后每次修改前确认。旧同步 API 保留原先显式写入授权语义，不提供交互审批。上述限制针对内置文件工具。编译、测试等白名单命令仍会运行项目代码，只在可信的项目中使用。
- 统一的 ToolResult 记录执行结果、错误和退出码。连续三次工具、参数、结果相同时提醒，第五次停止。此检测只覆盖连续相同操作。
- 规划步骤修改 Python 文件后执行固定的编译和单元测试，失败进入原有失败与重规划流程。对无法自动验收的结果标注待人工确认。completed 仅表示步骤执行结束，不能保证需求已全部实现。
- 本地运行事件保存在 data/traces 下，每次运行一个 JSONL 文件，记录事件名、状态、步骤和时间，不写入参数、消息正文或 Diff。普通会话与任务仍按原逻辑保存。可自行定期清理旧轨迹。
- 新 Web 接口使用 POST /api/jobs 发起任务，GET /api/jobs/{id} 查询进度，POST /api/jobs/{id}/decision 与 /stop 分别处理审批和停止。同一时间仅接受一个后台任务，重启后内存中的运行与审批不保留。返回进度事件，不提供逐字流式输出。

### Token 用量、缓存与前缀对比

Web 在每次运行中汇总成功返回的模型响应。展开「执行记录」查看各次调用的输入、输出、合计、缓存命中和未命中 Token。重开历史可查看最近一次保存的运行。CLI 设置 CODE_AGENT_CONTEXT_DEBUG=1 后可在标准错误流查看相同统计，交互式 CLI 的累计范围是当前进程中的一次会话。

缓存命中率按有完整缓存计数的响应汇总，计算方式为总命中数除以总命中与未命中之和。优先读取 DeepSeek 的缓存字段，也支持 prompt_tokens_details.cached_tokens。缺失数据不按零处理，部分统计显示星号，分母为零则显示横线。缓存命中是输入的子集，不额外计入总量。

本地前缀比较以完整消息为单位，另外检查工具定义、系统消息和项目指令。服务端如何分词和复用缓存无法由消息前缀直接判断。Web 在内存中保留最近 64 个对话的上一轮请求摘要，重启或淘汰后重新建立基准。摘要、正文与工具参数均不写入用量日志。

### 上下文与工具历史

- 同一次任务或修复循环复用项目指令快照，下一次用户请求或恢复任务时刷新。工具定义按当前权限生成，在一次对话循环内保持稳定。
- 普通 Web 对话将近期工具交互与可见消息分开。小型读取和目录列表保存调用 ID、路径、结果摘要，不额外保存工具输出。追问时通过原只读工具核对内容，只有一致时才重建结果。失效的内容提示模型按需重读。可见回答本身仍按原规则保存。
- 单条工具结果最多 4096 个字符。恢复时优先最近的完整批次，最多 16 次调用、16384 个额外字符。大结果、带说明的调用、混合批次和其他工具仅保留工具名称和成功状态。不会重放写入、恢复或命令。旧版对话继续使用可见文本。失败后未获得回答的输入保留在页面，不再作为历史指令发送。
- 请求模型前检查角色、字段、工具调用与结果是否配对。开始执行一批工具前先验证所有调用的 ID 与参数结构。参数的具体业务约束、权限与审批仍由工具层处理。

## 提示词和按需技能

### 选择技能

Web 输入框上方的「技能」支持自动匹配、关闭或手动指定。选择具体技能后可查看说明，运行时标题和执行记录显示实际命中的技能。新建对话恢复自动匹配。CLI 示例：

```bash
.venv/bin/code-agent skills
.venv/bin/code-agent chat --skill code-review
.venv/bin/code-agent run "梳理用户模块的测试缺口" --skill write-tests
.venv/bin/code-agent auto "分析目录结构" --skill off
```

chat、auto、run、repair、resume 均接受 --skill。默认 auto 从用户原始请求按关键词选择一项，优先最早出现的匹配，同位置取最长词。没有命中就不加载。CLI 交互对话的手动选择对本次进程有效；自动模式逐轮匹配。任务恢复时 auto 沿用保存的选择，需要时可以显式指定其他技能。技能只提供工作方法，执行模式、文件权限和审批单独控制。

### 新增一个技能

在 src/mini_agent/skills 下创建 explain-code/SKILL.md。首部使用以下单行字段格式，name 与目录名一致，triggers 是可选的竖线分隔短语。省略 triggers 的技能只能手动选择。

```markdown
---
name: explain-code
description: 用调用顺序解释一段代码，并给出最小示例。
metadata:
  triggers: 讲解代码|逐行解释
---
从实际入口出发列出关键调用。选取一个输入，说明每一步改变了哪些状态。
```

只使用经过审核的本地文件。单个文件最多 24000 字节，头部最多 2048 字节。名称限小写英文、数字及连字符，auto 和 off 为保留词。程序不会加载符号链接，也不会执行技能内的脚本。保存后刷新 Web 页面或运行 skills 查看清单。运行期间复用选中的正文，下一次请求再读取。技能会改变输入前缀，可在执行记录观察实际缓存数据。

### 编辑提示词

src/mini_agent/prompts/ 中的 system.md 管理基本行为和示例，planner.md 与 plan.md 管理规划，replan.md、task_step.md、resume.md 管理重规划、步骤与恢复，repair_start.md 和 repair.md 管理修复，project.md、readonly.md、writable.md 提供项目与权限说明。保留模板的 $变量名，字面美元符号写成 $$。变量替换仅执行一次。编辑模板后重启服务或命令行进程。模板与技能均会随 wheel 安装。

## Agent 状态栏与上下文压缩

Web 页面的状态栏显示当前步骤、循环轮次、工具调用、当前步骤修改文件数、权限、最近失败事件和本次模型输入预算。执行记录中的颜色进度条展示最近一次 Agent 循环的本地估算，用量面板仍按接口实际返回的数据汇总。CLI 在模型调用前输出状态，工具结果附带当时的轮次、剩余轮次、权限和预算快照。状态轨迹不新增文件名和用户原文。

可在本地 .env 里调整 CODE_AGENT_CONTEXT_WINDOW（默认 32768）和 CODE_AGENT_OUTPUT_RESERVE（默认 4096，同时用作 max_tokens）。根据实际模型支持范围设置并重启。输入上限为窗口减去输出预留，估算包括系统消息、工具定义和交互历史。估算按字符类型近似，特殊字符、代码和模型模板可能造成偏差。

- 约 60% 时精简旧工具结果，保留调用关系、错误和退出码。
- 约 80% 时按完整轮次批量提取历史要点，优先保留原始目标、约束线索和最近结果，目标约 65%。超过 90% 或输入上限时进一步缩短工具内容。当前用户请求和系统规则不截断，仍超限时停止并提示调整。独立规划请求超限时直接提示。
- 普通对话里点击「压缩上下文」或发送 /compact，CLI chat 也支持该命令。保留最近一轮，整理更早的历史，下次发送生效。原文很短、无收益或已整理时跳过。Web 保存整理位置，原始对话可随时回看。
- 摘要为本地规则节选，不请求模型。可能遗漏细节，重要约束建议另存 AGENTS.md。手动压缩不会产生额外模型费用，改变前缀可能暂时降低缓存命中率。

## 提示词对照评测

在 Web 侧栏打开「提示词评测」，或在项目根目录运行以下命令。

```bash
.venv/bin/code-agent eval
.venv/bin/code-agent eval --live
.venv/bin/code-agent eval --live --repeat 3
```

第一条命令与 Web 预演均不请求模型。程序固定模拟一次读取和一次回答，走实际的提示词、技能、上下文预算与工具执行流程。此时只有输入估算可供比较，不给正确率、实际用量或模型耗时打分。

带 --live 的命令会向已配置的模型发送提示词、匹配的技能和虚拟题目，可能计费。每轮四题、每题三组，每组每题最多四次逻辑模型调用，最多五轮。网络重试另计。测试只提供内存中的 demo.py，不加载工作区 AGENTS.md，不允许真实文件操作与命令执行。每个样本使用新 Agent，不继承对话，轮换组别顺序以减轻缓存顺序偏差。

| 组别 | 系统提示词 | 技能 |
|---|---|---|
| A | prompts/baseline.md | 关闭 |
| B | prompts/system.md | 关闭 |
| C | prompts/system.md | 自动 |

题库在 src/mini_agent/evaluation.py 的 CASES 中。实测要求成功读取文件、按要求返回 JSON 且答案和类型正确。异常也占用分母。先看逐题失败原因，再比较输入输出、工具次数、耗时和按 Token 加权的缓存命中率。缺少任一调用的完整用量时对应汇总字段留空。四道只读题仅测代码理解与指令遵循，无法验证修改代码的能力。

报告保存在 data/evaluations/，Web 列出最近十份。逐题记录含系统提示与工具定义的摘要标识，不保存回答或工具内容。比较两份实测报告时核对题库标识、模型、重复次数、预算和提示词版本，尽量只改一个条件。修改模板后重启进程。
