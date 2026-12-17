# Web 前端 JavaScript 逻辑说明

对应源码：`src/mini_agent/web/static/app.js`

## 1. 模块职责

`app.js` 是浏览器端交互控制器，负责读取用户输入、调用 FastAPI、维护当前会话状态、展示历史记录和渲染 Agent 回复。它不执行 Agent、不调用 LLM，也不直接读写项目文件。

前端包含两种彼此独立的使用模式：

- **普通对话（Chat）**：按日常 AI 聊天方式显示用户消息和 Agent 的最终回复；
- **Coding Task**：展示任务状态、执行步骤、步骤结果和任务报告。

两种模式可以共用后端历史 API，但不能把任务步骤、任务状态或任务报告混进普通聊天消息区。

## 2. 前端状态

`state` 保存：

- `mode`：当前工作模式，`chat` 或 `task`；
- `busy`：是否正在等待后端；
- `currentConversationId`：当前普通会话 ID 或任务 ID；
- `currentConversationType`：当前记录类型；
- `conversations`：后端返回的统一历史摘要数组。

当前记录 ID 还会写入浏览器 `localStorage`。页面刷新时先重新请求后端历史列表，再尝试恢复上次打开的记录。历史正文仍以服务器 JSON 为准，浏览器只保存最后打开的 ID。

## 3. API 通信

`apiRequest(path, options)` 统一封装 `fetch`、JSON 解析和错误处理。

主要接口：

| 操作 | API |
|---|---|
| 普通对话 | `POST /api/chat` |
| 历史列表 | `GET /api/conversations` |
| 历史详情 | `GET /api/conversations/{id}` |
| 删除历史 | `DELETE /api/conversations/{id}` |
| 创建任务 | `POST /api/tasks` |
| 恢复任务 | `POST /api/tasks/{id}/resume` |

普通对话每次请求都会传递 `conversation_id`。首次请求没有 ID，后端创建会话并返回 ID；后续请求复用这个 ID。普通对话消息由后端持久化为 `user` 和 `assistant` 两种角色，前端只渲染这两类消息。

## 4. 普通对话与任务历史分离

`renderHistoryList()` 将统一历史数组拆分为两组：

- `type` 不等于 `task` 的记录放入 `chat-history-list`；
- `type=task` 的记录放入 `task-history-list`。

`renderHistoryItems()` 负责渲染单组历史的打开按钮、标题、类型/状态和删除按钮。两组历史有各自独立的 DOM 容器，因此任务记录不会作为普通对话记录出现，也不会在普通聊天消息区显示任务报告。

点击普通对话历史时，`openConversation()` 恢复 `messages` 并显示 `conversation` 面板；点击 Coding Task 历史时，显示独立的 `task-detail-panel`。两种数据仍由统一历史接口管理，分离的是界面展示，不会丢失后端原有任务数据。

`deleteConversation()` 在删除前使用 `window.confirm()` 二次确认。删除成功后刷新历史；如果删除的是当前记录，则清空当前界面和最后打开 ID。

## 5. Markdown 安全渲染

`renderMarkdown()` 是一个轻量 Markdown 渲染器，支持：

- 标题；
- 粗体、斜体；
- 有序列表、无序列表；
- 行内代码；
- fenced code block；
- 段落和换行。

安全原则是先使用 `escapeHTML()` 转义原始文本，再将受支持的 Markdown 语法转换为固定 HTML 标签。模型内容中的 `<script>`、事件属性等不会作为原始 HTML 插入页面。

行内代码先被提取到临时占位符，完成普通文本 Markdown 处理后再恢复，避免代码中的下划线、星号等字符被误判为斜体或粗体。代码块内容单独转义后放入 `pre/code`。

这是有意控制范围的轻量实现，不支持完整 CommonMark、表格、图片、链接自动识别或代码高亮；后续如需扩展，应继续保持 HTML 转义原则。

## 6. 任务详情与恢复

`renderTaskDetail()` 只用于 Coding Task 区域，展示任务状态、任务消息、最近报告和步骤结果。对可恢复状态显示恢复按钮。

`resumeCurrentTask()` 调用任务恢复接口，成功后重新读取统一历史详情，确保界面显示的是后端最新持久化数据。任务报告和步骤不会被追加到普通对话的 `conversation` 容器中。

## 7. 输入与模式切换

`handleSubmit()` 是统一表单入口，根据 `mode` 调用 `sendChat()` 或 `createTask()`。

普通对话由 `sendChat()` 发起请求，并在聊天区显示用户本轮输入和 Agent 返回的最终文本。Coding Task 由 `createTask()` 发起请求，结果显示在任务详情面板。

Enter 提交，Shift+Enter 换行。请求期间 `setBusy()` 禁用输入和发送按钮，避免同一个 Agent 实例同时处理多次请求。

“新建对话”会清除当前 ID，但不会删除任何历史记录。切换到 Coding Task 会进入任务创建模式；点击历史记录则会打开其对应类型的详情。

## 8. 安全边界与限制

前端 Markdown 转义只负责安全显示，不是 Agent 工具权限控制。文件写入权限仍由后端根据 `allow_file_writes` 和工具层安全策略决定。删除历史只删除后端历史 JSON，不会回滚代码修改。

当前使用普通 HTTP 请求，任务执行期间页面等待响应；没有 SSE/WebSocket 实时步骤推送。Markdown 是常用语法子集，删除历史使用浏览器原生确认框。失败的普通对话会由后端保留用户消息，但 API 失败响应不包含新建会话 ID，前端需要通过刷新历史找到该记录。
