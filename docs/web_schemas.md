
# Web API 数据结构（schemas.py）

## 1. 模块职责

`src/mini_agent/web/schemas.py` 定义 Web API 使用的请求模型和响应模型。

它不负责执行 Agent，也不处理 HTTP 路由。它的主要职责是在用户请求进入业务层之前验证数据，并统一 API 的输入输出格式。

本模块使用 Pydantic 和 FastAPI 的数据验证机制。

## 2. 为什么需要数据模型

浏览器向后端发送 JSON，例如：

```json
{
  "message": "分析项目结构",
  "allow_file_writes": false
}
```

后端不能直接假设用户一定发送了正确的数据。

例如，用户可能发送：

- 空字符串；
- 缺少必要字段；
- 错误的数据类型；
- 超出限制的重新规划次数；
- 后端没有定义的额外字段。

Pydantic 模型负责在请求进入业务逻辑之前检查这些内容。

## 3. 请求模型

### ChatRequest

普通对话请求。

字段：

- `message`：用户输入，长度限制为 1 到 20000。
- `allow_file_writes`：是否允许本次对话修改项目文件，默认 `False`。

`validate_message()` 会去除首尾空格，并拒绝纯空白内容。

### TaskRunRequest

创建并执行 Coding Task 的请求。

字段：

- `task`：任务描述。
- `allow_file_writes`：文件写入授权，默认关闭。
- `max_replans`：最大重新规划次数，范围为 0 到 2，默认 2。

它与现有 `Agent.plan_and_execute()` 的参数保持一致。

### TaskResumeRequest

恢复历史任务的请求。

字段：

- `allow_file_writes`：恢复过程中是否允许修改文件。
- `max_replans`：恢复执行期间允许的最大重新规划次数。

恢复任务不会自动继承之前的写入授权。每次恢复都必须重新明确授权。

## 4. 响应模型

### ChatResponse

包含 Agent 返回的文本：

- `response`

### TaskRunResponse

包含：

- `task_id`：任务唯一 ID。
- `status`：任务状态。
- `report`：Agent 生成的执行报告。
- `task`：完整任务状态。

### TaskListResponse

包含任务摘要列表：

- `tasks`

### TaskDetailResponse

包含指定任务的完整状态：

- `task`

### HealthResponse

包含：

- `status`
- `service`

## 5. 输入验证原理

`Field` 用于声明字段约束。

例如：

```python
max_replans: int = Field(default=2, ge=0, le=2)
```

表示：

- 默认值为 2；
- 最小值为 0；
- 最大值为 2。

`field_validator` 用于编写额外验证逻辑。

`ConfigDict(extra="forbid")` 表示拒绝模型未定义的字段。

验证失败时，FastAPI 会返回 HTTP 422，不会调用 Agent。

## 6. 模块关系

```text
浏览器 JSON
    |
    v
FastAPI 路由
    |
    v
Pydantic 请求模型
    |
    | 验证通过
    v
AgentService
    |
    v
现有 Agent
```

响应则通过响应模型进行格式约束。

## 7. 测试

对应测试文件：

`tests/test_web_app.py`

重点测试：

- 空输入；
- 未知字段；
- 参数范围；
- 请求字段传递；
- 响应结构。

## 8. 当前限制

- 单次输入最大长度为 20000 个字符。
- 最大重新规划次数为 2。
- 第一版不支持文件上传。
- 第一版不支持流式输出。
- 文件写入授权默认关闭。
