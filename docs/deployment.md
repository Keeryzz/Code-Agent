
# 安装、部署与安全说明

本文说明如何安装 Code Agent、启动 CLI/Web 服务、运行发布前检查，以及当前版本的安全边界。

## 1. 环境要求

- Python 3.10 或更高版本
- 能访问 DeepSeek API 的网络环境
- DeepSeek API Key（仅执行需要模型的命令时需要）

建议在 Linux 或 WSL 中，从项目根目录执行以下命令。

## 2. 安装

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
[ -f .env ] || cp .env.example .env
```

编辑项目根目录的 `.env`，填入：

```dotenv
DEEPSEEK_API_KEY=你的_API_Key
```

不要将 `.env`、API Key 或任务运行数据提交到 Git。

安装完成后检查命令入口：

```bash
code-agent --help
code-agent --version
```

如果暂时不使用安装入口，也可以在项目根目录通过源码运行：

```bash
PYTHONPATH=src python -m mini_agent --help
```

## 3. 启动 Web 界面

```bash
source .venv/bin/activate
PYTHONPATH=src python -m mini_agent.web.app
```

浏览器访问：

- Web 界面：`http://127.0.0.1:8000`
- 健康检查：`http://127.0.0.1:8000/api/health`
- API 文档：`http://127.0.0.1:8000/docs`

停止服务使用 `Ctrl+C`。

默认只监听 `127.0.0.1`。不要为了方便而改成 `0.0.0.0`，也不要把该端口转发到公网或不可信局域网。

## 4. 发布前检查

在项目根目录执行：

```bash
python -m compileall -q src tests
PYTHONPATH=src python -m unittest discover -s tests -v
node --check src/mini_agent/web/static/app.js
python -m pip check
```

构建 wheel 并检查静态资源是否被打包：

```bash
rm -rf dist
python -m pip wheel . --no-deps --no-build-isolation -w dist
python - <<'PY'
from pathlib import Path
from zipfile import ZipFile

wheels = list(Path("dist").glob("*.whl"))
assert len(wheels) == 1, f"预期构建一个 wheel，实际找到 {len(wheels)} 个"

with ZipFile(wheels[0]) as archive:
    names = set(archive.namelist())

required = {
    "mini_agent/web/static/index.html",
    "mini_agent/web/static/styles.css",
    "mini_agent/web/static/app.js",
}
missing = required - names
assert not missing, f"安装包缺少 Web 静态资源：{sorted(missing)}"

print("安装包检查通过：Web 静态资源均已包含。")
PY
```

如果 `--no-build-isolation` 因本地构建依赖缺失而失败，可先联网安装构建依赖，再执行普通的 `python -m pip wheel . --no-deps -w dist`。

## 5. 当前安全措施

- 文件操作限定在 Code Agent 项目工作目录内，并对解析后的路径进行边界检查。
- `.env`、密钥文件和忽略目录不会通过常规文件工具读取。
- 文件写入和备份恢复需要显式的 `allow_file_writes` 授权；默认关闭。
- 命令执行采用固定白名单、参数数组和 `shell=False`，并设置超时及输出长度上限。
- 文件修改前创建备份，支持查看 Diff 和恢复。
- Web 服务默认只监听本机回环地址。
- API Key 由后端读取，不作为 Web API 响应字段返回。
- 任务 ID 在任务存储层进行格式校验，任务 JSON 使用临时文件和原子替换保存。

## 6. 使用边界与风险

1. **本机服务没有用户认证。** 当前设计面向单用户本机使用，不应暴露到公网或不可信网络。
2. **写入授权权限较大。** 勾选文件写入后，Agent 可以在工作目录的安全限制范围内创建或修改文件。执行重要任务前应检查任务描述，并保留 Git 提交或其他备份。
3. **任务记录保存在本地。** `data/tasks/` 可能包含用户任务描述、执行结果和代码上下文，应按本地敏感数据保护，不要随意分享。
4. **模型输出不等于可信指令。** 对 Agent 生成的代码修改、命令结果和项目指令应进行人工检查。
5. **同步 HTTP 请求没有实时流式进度。** 长任务需要等待服务端完成；不要在同一个实例上同时发起多个长任务。
6. **本地安全限制不是操作系统级沙箱。** 不要在包含高价值凭据或生产数据的目录中无审查地运行 Agent。

## 7. 当前版本限制

- 单进程、单 Agent 实例；Web 服务内部串行处理 Agent 操作。
- 暂无登录认证、用户隔离、后台任务队列、WebSocket 或流式输出。
- 不提供公网部署配置。
- Multi-Agent、Reflection 和并行执行不属于当前版本范围。
