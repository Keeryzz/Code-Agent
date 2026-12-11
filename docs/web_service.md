# Web Service：Agent 业务服务层

## 1. 模块职责

`src/mini_agent/web/service.py` 是 FastAPI 路由与核心 Agent 之间的业务适配层。它不负责解析 HTTP 请求，也不直接编写页面，而是统一处理：

- Agent 和本地存储的延迟初始化；
- 普通 Chat 会话的创建、上下文隔离和消息持久化；
- Coding Task 的执行结果、标题和可见消息持久化；
- Chat 与 Coding Task 的统一历史列表、详情和删除；
- 保留原有任务 API 所需的 `list_tasks()`、`get_task()` 等兼容方法。

这样做的好处是：HTTP 层只负责接收参数和返回数据，Agent 继续专注于推理和工具执行，历史管理集中在 Service 中。

## 2. 初始化与依赖关系

`AgentService.__init__()` 接收可选的 `AppConfig` 和 Agent。测试时可以注入临时配置目录与 Fake Agent；正常运行时则由 `_ensure_runtime()` 延迟创建：

- `TaskStorage(config.tasks_dir)`：保存 Coding Task；
- `ConversationStorage(config.tasks_dir / "conversations")`：保存普通 Chat；
- `Agent(task_storage=...)`：执行对话和代码任务。

`_require_model_access()` 会先初始化运行环境，再检查 API Key。读取历史记录不需要调用模型，因此历史查询方法只初始化存储，不检查 API Key。

## 3. 普通对话：`chat_conversation()`

输入：用户消息、可选 `conversation_id`、文件写入权限。

输出：`conversation_id`、标题 `title`、模型回答 `response`。

执行逻辑：

1. 没有会话 ID 时创建新会话；有 ID 时读取对应 JSON，错误 ID 或不存在的会话会明确报错。
2. 从历史记录中提取之前已经完成的 `user` 和 `assistant` 消息。
3. 先把当前用户消息写入 JSON。这样即使模型调用失败，用户输入也不会丢失。
4. 对真正的 Agent 实例，临时将 `agent.messages` 设置为 system prompt + 当前会话历史，然后调用 `Agent.chat()`。
5. 成功后保存 assistant 最终回答；失败时不伪造回答。
6. 在 `finally` 中将 Agent 的内存消息重置为 system prompt，防止不同会话串线。

这里仅持久化用户可见的 user/assistant 消息，不保存模型隐藏推理或工具调用内部上下文。Agent 在一次请求内部仍可正常使用工具；下一次请求会从该会话保存的可见对话重建上下文。

旧 `chat()` 方法仍保留，供不需要持久化会话的旧调用方使用。

## 4. Coding Task 历史

`run_task()` 调用 `Agent.plan_and_execute()`，然后读取 Agent 当前任务状态。Service 在原任务状态上补充：

- `type: "task"`；
- 根据用户请求生成的 `title`；
- `messages`：用户任务请求和 Agent 最终报告；
- `report`：最近一次任务报告。

最后通过 `TaskStorage.save()` 保存扩展后的状态。任务步骤及每一步的结果仍由原 TaskManager 保存，不改变其执行机制。

`resume_task()` 在原任务历史后追加“继续执行这个任务。”和本次报告。历史详情因此能保留多次恢复的可见结果。

## 5. 统一历史方法

- `list_conversations()`：合并普通会话摘要和任务摘要，按 `updated_at` 倒序排列。
- `get_conversation(id)`：`chat-` 前缀的 ID 从 ConversationStorage 读取；其他 ID 按任务 ID 从 TaskStorage 读取。
- `delete_conversation(id)`：根据 ID 类型删除对应 JSON。

旧任务没有 `title` 或 `messages` 时，详情读取阶段会根据 `user_request`/`goal` 补出标题和用户消息，避免要求用户手动迁移旧文件。新字段在下一次任务保存时会写入文件。

删除历史只删除 JSON 记录，不会撤销 Agent 对项目文件的修改。

## 6. 并发与锁

Service 使用 `RLock` 将 Agent 操作和历史写入串行化。原因是当前 Agent 实例的 `messages` 和 TaskManager 当前任务状态都是可变共享状态；如果两个请求同时使用同一个 Agent，可能发生上下文或任务状态交叉。当前版本优先保证正确性，后续如需并发执行，应先为每个会话/任务隔离 Agent 状态。

## 7. 与其他模块的关系

- `Agent`：负责 LLM 调用、工具循环、任务规划和步骤执行。
- `ConversationStorage`：负责普通 Chat JSON 的读写。
- `TaskStorage`：负责 Coding Task JSON 的读写。
- `web.schemas`：定义 API 的输入输出结构。
- `web.app`：调用本 Service 并将异常映射为 HTTP 状态码。

## 8. 测试

`tests/test_web_service.py` 覆盖旧 chat 委托、任务执行与恢复等兼容功能。

`tests/test_conversation_api.py` 覆盖普通会话持久化、同会话上下文恢复、Agent 内存上下文清理、模型失败时保留用户消息、统一历史合并和删除。