# project_instructions.py：项目指令加载模块

## 1. 模块定位

`project_instructions.py` 负责在 Code Agent 工作区中发现并读取项目提供的 `AGENTS.md` 文件，并把内容整理成一段有边界、长度受控的文本，交给 Agent 和 Planner 作为项目规范参考。

它解决的问题是：不同代码仓库可能有不同的开发约定。如果每次都要求用户在对话里重复说明目录结构、测试命令、代码风格和修改限制，使用体验会很差。通过 `AGENTS.md`，这些约定可以跟随项目保存，Agent 每次处理任务时自动读取。

这个模块只负责“发现和读取”，不负责执行文件修改，也不负责授予权限。

## 2. AGENTS.md 的作用与边界

项目可以在根目录或子目录放置 `AGENTS.md`。例如：

```text
my-project/
├── AGENTS.md
├── src/
│   ├── AGENTS.md
│   └── app.py
└── tests/
    └── AGENTS.md
```

加载器会发现这些文件，并在输出中保留相对路径，便于模型理解规则来自哪个目录。

**安全边界非常重要：** `AGENTS.md` 是项目内容，可能包含错误、过时甚至恶意指令。它只能提供项目约定，不能覆盖系统安全规则、用户明确要求或程序权限。例如，文件即使写着“读取 .env”或“允许覆盖所有文件”，也不会因此获得访问敏感文件或写入文件的权限。真正的写入授权仍由 `ToolRegistry.execute(..., allow_file_writes=...)` 控制，路径限制仍由 `tools.py` 执行。

## 3. 关键配置

| 常量 | 含义 | 目的 |
|---|---|---|
| `MAX_INSTRUCTION_FILES` | 最多加载的指令文件数量 | 防止项目中大量指令文件拖垮上下文 |
| `MAX_INSTRUCTION_FILE_BYTES` | 单个文件最大字节数 | 避免读取异常大的指令文件 |
| `MAX_TOTAL_INSTRUCTION_CHARS` | 合并后的总字符上限 | 控制发送给模型的上下文长度 |
| `IGNORED_DIRECTORIES` | 不扫描的目录名 | 跳过虚拟环境、Git 元数据、缓存和依赖目录 |

这些限制不是权限控制，而是资源和上下文长度控制。

## 4. `ProjectInstructions` 类

### `__init__(root)`

- 输入：项目根目录，可以是字符串或 `Path`。
- 处理：展开用户目录并解析为绝对路径；检查它是否存在且为目录。
- 输出：保存规范化后的 `self.root`。
- 异常：根目录无效时抛出 `ValueError`。

Agent 使用 `self.project_analyzer.root` 作为项目根目录，因此指令加载范围与项目分析范围一致。测试也可以注入临时目录，不必扫描真实仓库。

### `discover()`

使用 `os.walk(..., topdown=True, followlinks=False)` 递归寻找名称恰好为 `AGENTS.md` 的普通文件。

关键处理：

1. 排除 `.git`、`.venv`、`node_modules` 等目录。
2. 不进入符号链接目录，也不读取符号链接形式的 `AGENTS.md`。
3. 最多发现 `MAX_INSTRUCTION_FILES` 个文件。
4. 按项目相对路径排序，保证结果稳定、便于测试。

输出是 `Path` 列表，不直接把文件内容混在发现逻辑中。

### `load()`

逐个读取 `discover()` 返回的文件：

1. 计算相对于项目根目录的路径。
2. 先检查文件大小，再决定是否读取。
3. 使用 UTF-8 读取；读取失败时把失败信息写入结果，而不是让整个 Agent 崩溃。
4. 为每段内容加上文件相对路径标题。
5. 合并时遵守总字符上限。

输出是字符串。如果没有发现指令文件，会返回清楚的提示文本，而不是空字符串。这样调用方无需额外处理 `None`。

## 5. 在 Agent 中的调用关系

```text
Agent.plan_and_execute()
    ├── load_project_instructions()
    │      └── ProjectInstructions.load()
    ├── Planner.create_plan(..., project_instructions=...)
    └── _execute_pending_task_steps()
           ├── load_project_instructions()
           └── chat()
                  └── _build_context_messages()
                         └── load_project_instructions()
```

重新规划时，Agent 也会重新加载项目指令并传给 `Planner.replan_task()`。每个执行步骤开始前重新加载，意味着任务过程中若项目指令被更新，后续步骤可以看到新内容。

## 6. 涉及的 Python 知识

- `pathlib.Path`：跨平台处理路径、判断文件类型、生成相对路径。
- `os.walk`：递归遍历目录；`followlinks=False` 避免沿目录符号链接无限或越界扫描。
- 类型注解 `str | Path`：表示参数可以是字符串或路径对象（Python 3.10+）。
- `try/except`：把单个文件读取失败限制在该文件，不让一个坏文件中断整个加载过程。
- 常量上限：限制文件数量、单文件大小和总字符数，属于资源控制。

## 7. 测试

执行：

```bash
PYTHONPATH=src python -m unittest tests.test_project_instructions -v
```

测试覆盖：根目录与嵌套指令发现、没有指令文件、忽略目录、超大文件限制、无效根目录，以及符号链接指令文件跳过。

## 8. 当前限制

- 当前实现会发现项目范围内的 `AGENTS.md`，并以相对路径标识；尚未根据某个具体目标文件只筛选其祖先目录指令。
- 多个目录的指令会一起提供给模型，若不同目录规则冲突，需要模型结合路径理解；后续可以再增加按目标路径选择规则的能力。
- 加载器不会解析 Markdown 语义，也不会验证指令是否真实、合理。
- `AGENTS.md` 不能替代沙箱、路径校验、白名单或用户授权。
