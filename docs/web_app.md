
# FastAPI 应用入口（app.py）

## 1. 模块职责

`src/mini_agent/web/app.py` 是 Code Agent Web 后端的 HTTP 接口入口。

它使用 FastAPI 定义路由，将浏览器请求交给 `AgentService`，并把业务结果转换为 HTTP 响应。

它不直接实现 Agent Loop、Planner 或任务持久化逻辑。

## 2. 应用创建

核心函数：

```python
create_app(service=None)
```

负责：

1. 创建 FastAPI 应用；
2. 创建或接收 AgentService；
3. 将 Service 保存到 `application.state`；
4. 注册所有 API 路由。

允许注入 Service 是为了测试时使用 Mock，不必连接真实模型。

## 3. API 接口

### GET /api/health

检查服务是否正常。

示例响应：

```json
{
  "status": "ok",
  "service": "code-agent"
}
```

不需要 API Key。

### POST /api/chat

普通对话。

请求：

```json
{
  "message": "分析项目结构",
  "allow_file_writes": false
}
```

响应：

```json
{
  "response": "Agent 的回答"
}
```

### POST /api/tasks

创建并执行一个 Coding Task。

请求：

```json
{
  "task": "检查项目中的配置模块",
  "allow_file_writes": false,
  "max_replans": 2
}
```

响应包含：

- `task_id`
- `status`
- `report`
- `task`

任务执行逻辑由现有 `Agent.plan_and_execute()` 负责。

### GET /api/tasks

查看任务摘要列表。

不需要 API Key。

### GET /api/tasks/{task_id}

查看指定任务的完整状态。

不需要 API Key。

### POST /api/tasks/{task_id}/resume

恢复历史任务。

请求：

```json
{
  "allow_file_writes": false,
  "max_replans": 2
}
```

恢复逻辑由现有 `Agent.resume_task()` 负责。

## 4. HTTP 状态码

当前接口使用：

| 状态码 | 含义 |
|---|---|
| 200 | 请求成功 |
| 400 | 请求参数或业务输入不合法 |
| 404 | 任务不存在 |
| 409 | 当前任务状态不允许执行该操作 |
| 422 | Pydantic 请求验证失败 |
| 503 | 未配置模型 API Key |
| 500 | 未预期的服务器内部错误 |

## 5. 同步路由

现有 Agent 的主要方法都是同步方法。

因此第一版使用普通 `def` 路由，让 FastAPI 在线程池中运行同步业务代码。

不为了 Web 接入而修改 Agent 的内部执行模型。

## 6. 本机安全

启动配置固定为：

```python
host="127.0.0.1"
port=8000
```

只监听本机回环地址。

第一版不开放局域网和公网，也不配置跨域访问。

文件写入授权默认关闭。只有请求明确传入：

```json
{
  "allow_file_writes": true
}
```

Service 才会把授权传递给 Agent。现有工具层的安全检查仍然生效。

注意：本机服务不等于具有完整身份认证。不要将服务端口转发到公网，也不要把它配置成公开访问的服务器。

## 7. 启动方式

在项目根目录执行：

```bash
PYTHONPATH=src python -m mini_agent.web.app
```

启动后访问：

- `http://127.0.0.1:8000/api/health`
- `http://127.0.0.1:8000/docs`

`/docs` 是 FastAPI 自动生成的交互式 API 文档。

## 8. 测试

对应测试：

- `tests/test_web_app.py`
- `tests/test_web_service.py`

使用 FastAPI TestClient 和 Mock，不需要真实模型 API。

## 9. 当前限制

- 不支持流式输出。
- 不支持 WebSocket。
- 不支持用户认证和多用户隔离。
- 不支持后台任务队列。
- 任务执行期间，同一个 Agent 的其他业务操作会等待锁释放。
