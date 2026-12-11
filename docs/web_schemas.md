# Web Schemas：API 数据结构

## 1. 模块职责

`src/mini_agent/web/schemas.py` 使用 Pydantic 定义 Web API 的请求体和响应体。它处于 HTTP 边界：负责验证外部输入、限制字段范围，并约束返回数据形状；不负责调用 Agent 或读写文件。

## 2. 普通对话结构

### `ChatRequest`

- `message`：必填，长度 1–20000，验证器会去除首尾空白并拒绝空字符串。
- `conversation_id`：可选；为空代表创建新会话，提供时代表继续已有会话。
- `allow_file_writes`：是否允许 Agent 使用写文件工具，默认关闭。
- `extra="forbid"`：拒绝未定义字段，避免客户端拼错字段却被静默忽略。

### `ChatResponse`

返回 `response`、`conversation_id` 和 `title`。客户端必须保存返回的会话 ID，后续消息才能进入同一个上下文。

## 3. 统一历史结构

- `ConversationListResponse`：`conversations` 数组，元素包含 ID、类型、标题、状态和时间等摘要字段。
- `ConversationDetailResponse`：`conversation` 对象，普通 Chat 包含消息数组；Coding Task 还包含步骤、步骤结果、任务状态和报告。
- `ConversationDeleteResponse`：返回 `deleted` 和被删除的 ID。

这里使用 `dict[str, Any]` 保存详情，是因为 Chat 记录与 Coding Task 结构不同；它们只在历史 API 层统一，不强行抹平底层数据差异。

## 4. 兼容的 Coding Task 结构

`TaskRunRequest`、`TaskResumeRequest`、`TaskRunResponse`、`TaskListResponse`、`TaskDetailResponse` 保留旧字段和旧 API。`max_replans` 限制在 0–2，任务文本同样限制长度并拒绝空白输入。

## 5. 健康检查

`HealthResponse` 仅包含服务状态和服务名称，不触发模型请求。

## 6. Python / Pydantic 知识

- `BaseModel` 将普通 Python 类变成带验证能力的数据模型。
- `Field` 用于声明长度和数值范围。
- `field_validator` 在模型创建时执行自定义校验。
- `ConfigDict(extra="forbid")` 控制未知字段策略。
- `str | None` 表示字段可以是字符串或 `None`，适合表达“可选会话 ID”。

## 7. 测试

`tests/test_web_app.py` 验证原有请求校验和任务路由。

`tests/test_conversation_api.py` 验证新的会话 ID、统一历史路由和消息持久化功能。