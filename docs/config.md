# config.py：统一配置模块

## 1. 模块定位

`config.py` 负责集中读取 Code Agent 的运行配置，例如模型 API 地址、模型名称、请求超时、任务数据目录和日志级别。CLI 与后续 Web 后端都应从这里取得配置，避免每个入口各自读取环境变量，造成默认值不一致。

API Key 是敏感信息，因此配置对象不会保存 API Key 字符串，只通过 `has_api_key` 判断是否配置。真正调用模型前由 `require_api_key()` 做明确检查。

## 2. 关键结构

### `AppConfig`

不可变的数据类，保存非秘密配置：

- `project_root`：当前 Code Agent 仓库根目录。
- `tasks_dir`：任务 JSON 数据目录。
- `api_base_url`、`model`、`request_timeout_seconds`：模型连接配置。
- `log_level`：日志级别。

`frozen=True` 防止运行过程中某个模块意外修改全局配置。

### `load_config()`

先从 Code Agent 仓库根目录加载 `.env`，再读取环境变量。环境变量可覆盖默认值，便于部署或测试时调整。函数会检查 URL、模型名、超时时间和日志级别，配置错误会尽早抛出 `ValueError`。

### `require_api_key()`

只在需要调用 LLM 的命令中使用。这样 `analyze` 和 `tasks` 这类本地操作不必配置 API Key 也能运行。

## 3. 与其他模块的关系

```text
CLI / 后续 Web 启动入口
        │
        ▼
    load_config()
        │
        ├── 检查 require_api_key()
        │
        ▼
    Agent / LLM
```

CLI 会先调用 `load_config()`，然后才延迟导入 `Agent`。这是因为现有 `llm.py` 在模块导入时读取模型环境变量；先加载 `.env`，才能确保 LLM 模块拿到正确配置。

## 4. 涉及的 Python 知识

- `dataclasses.dataclass`：用较少代码定义配置数据对象。
- `frozen=True`：创建不可变配置对象。
- `pathlib.Path`：规范化项目目录和任务目录。
- `os.getenv`：读取环境变量并提供默认值。
- `python-dotenv`：从 `.env` 文件加载环境变量。
- `@property`：把 API Key 是否存在封装为只读属性，而不保存密钥本身。

## 5. 安全与限制

- 不把 API Key 放入 `AppConfig`，降低日志或调试输出泄漏密钥的风险。
- `.env` 必须继续被 `.gitignore` 排除。
- `tasks_dir` 可以通过 `CODE_AGENT_TASKS_DIR` 调整；当前 Agent 工作区仍沿用既有工具模块的项目根目录限制，不因配置值而开放任意目录访问。
- 当前配置模块没有做复杂的配置文件热重载；进程启动时加载一次即可。

## 6. 测试

运行：

```bash
PYTHONPATH=src python -m unittest tests.test_config -v
```

测试默认值、环境变量覆盖、超时格式错误、日志级别错误，以及 API Key 不出现在配置对象表示中。
