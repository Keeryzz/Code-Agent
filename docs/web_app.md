# Web App：FastAPI HTTP 接口

## 1. 模块职责

`src/mini_agent/web/app.py` 创建 FastAPI 应用，挂载静态前端，并将 HTTP 请求转交给 `AgentService`。它负责 API 路由、请求/响应模型绑定和异常到 HTTP 状态码的转换，不直接操作 Agent 内部状态或 JSON 文件。

## 2. 应用创建

`create_app(service=None)` 支持注入 AgentService。正常运行时自动创建默认服务；测试时注入 Mock 或 Fake Service，从而不需要真实 API Key 或真实模型调用。

静态文件通过 `/static` 挂载，`GET /` 返回 `static/index.html`。`GET /api/health` 返回轻量健康状态。

## 3. 普通 Chat 接口

`POST /api/chat` 接收 `ChatRequest`，调用 `AgentService.chat_conversation()`。请求可带 `conversation_id`：

- 不带 ID：创建新会话；
- 带 ID：继续已有会话。

响应包含回答、会话 ID 和标题。前端必须保存会话 ID 并在后续请求中继续传递。

## 4. 统一历史接口

- `GET /api/conversations`：获取普通对话和 Coding Task 的合并历史列表。
- `GET /api/conversations/{conversation_id}`：读取一条历史的完整详情。
- `DELETE /api/conversations/{conversation_id}`：删除对应历史 JSON。

删除接口只删除历史数据，不会删除 Agent 曾经修改或创建的项目文件。

## 5. 旧 Coding Task 接口

原有接口继续保留：

- `POST /api/tasks`
- `GET /api/tasks`
- `GET /api/tasks/{task_id}`
- `POST /api/tasks/{task_id}/resume`

保留旧接口可以让当前前端和其他已有调用方逐步迁移到统一历史 API，而不需要一次性重写全部客户端。

## 6. 异常映射

`_raise_api_error()` 将业务异常转换为 HTTP 状态码：

- `FileNotFoundError` → 404；
- `ValueError` → 400；
- 缺少模型 API Key → 503；
- 其他 `RuntimeError` → 409；
- 未预期异常 → 500，且不向客户端泄露内部堆栈。

## 7. 模块关系

`app.py` → `schemas.py`（验证输入/输出）→ `service.py`（业务逻辑）→ `Agent` / `ConversationStorage` / `TaskStorage`。这种分层让 HTTP 层与 Agent 的具体实现保持解耦。

## 8. 测试

`tests/test_web_app.py` 覆盖健康检查、输入校验、任务创建/恢复和 404。

`tests/test_conversation_api.py` 覆盖 Chat 新建/续聊、统一历史列表/详情/删除，以及旧任务记录兼容性。