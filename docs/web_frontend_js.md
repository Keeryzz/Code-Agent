
# Web 前端 JavaScript 逻辑说明

对应源码：`src/mini_agent/web/static/app.js`

## 1. 模块定位

`app.js` 负责浏览器端的交互和 API 通信。

它不负责执行 Agent，不负责调用 LLM，也不直接读写项目文件。

它的职责是：

1. 获取用户输入。
2. 读取页面设置。
3. 调用 FastAPI 接口。
4. 处理 API 响应。
5. 更新聊天界面。
6. 加载和显示历史任务。
7. 发起任务恢复请求。

真正的 Agent 执行逻辑仍在 Python 后端。

## 2. 整体结构

JavaScript 主要分为以下几组功能。

### 2.1 页面元素与状态

`elements` 保存 HTML 元素引用，避免在每个函数中重复查找 DOM。

`state` 保存前端运行状态：

| 字段 | 含义 |
|---|---|
| `mode` | 当前是 chat 还是 task 模式 |
| `busy` | 是否正在等待请求 |
| `currentTaskId` | 当前选中的任务 ID |
| `tasks` | 最近加载的任务列表 |

这是一个简单的前端状态管理方式。

当前没有引入 React 等框架，因此由普通 JavaScript 对象保存状态。

## 3. API 通信

### `apiRequest(path, options)`

统一发送 HTTP 请求。

输入：

- `path`：API 路径。
- `options`：HTTP 方法、请求体等参数。

输出：

- 成功：解析后的 JSON 数据。
- 失败：抛出包含后端错误信息的 Error。

所有 API 请求都通过这个函数发送，避免每个业务函数重复实现 fetch 和错误处理。

### `checkHealth()`

调用：

`GET /api/health`

用来检查后端是否可用，并更新侧边栏连接状态。

## 4. 聊天消息

### `addMessage(role, content)`

负责向聊天区域添加消息。

`role` 区分用户和 Agent：

- `user`
- `assistant`

消息内容通过 `textContent` 设置，而不是直接作为 HTML 执行。

这样可以避免模型回复中的 HTML 被浏览器当成页面代码执行。

### `addTypingIndicator()`

显示 Agent 正在处理的提示。

当 API 返回或报错时，调用方会移除这个提示。

### `sendChat(message)`

调用：

`POST /api/chat`

请求格式：

```json
{
  "message": "用户输入",
  "allow_file_writes": false
}
```

响应格式：

```json
{
  "response": "Agent 回复"
}
```

这个接口主要用于普通对话。

## 5. Coding Task

### `createTask(message)`

调用：

`POST /api/tasks`

请求格式：

```json
{
  "task": "检查项目结构",
  "allow_file_writes": false,
  "max_replans": 2
}
```

这里的三个字段与后端 `TaskRunRequest` 完全对应。

成功后，前端：

1. 显示任务报告。
2. 保存 `task_id`。
3. 重新加载历史任务。
4. 更新当前任务详情。

### `loadTasks()`

调用：

`GET /api/tasks`

获取后端持久化的任务列表。

它不会自己创建任务，也不会修改任务状态。

### `renderTaskList()`

把任务数组转换成侧边栏中的任务按钮。

用户点击任务后，调用 `openTask()`。

### `openTask(taskId)`

调用：

`GET /api/tasks/{task_id}`

获取任务的完整状态，然后显示任务详情。

## 6. 断点恢复

### `resumeCurrentTask()`

调用：

`POST /api/tasks/{task_id}/resume`

请求体：

```json
{
  "allow_file_writes": false,
  "max_replans": 2
}
```

恢复任务时，前端仍然需要重新传递本次写入授权。

前端不会自动沿用之前的写入授权。

后端 Agent 负责真正执行恢复逻辑，包括重新检查项目当前状态、恢复未完成步骤和继续执行。

## 7. 用户输入处理

### `handleSubmit(event)`

这是输入表单的统一入口。

主要步骤：

1. 阻止浏览器默认表单提交。
2. 读取输入并去除首尾空白。
3. 清空输入框。
4. 根据当前模式选择不同 API。
5. 等待响应。
6. 恢复按钮和输入框状态。

普通对话调用 `sendChat()`。

Coding Task 调用 `createTask()`。

### Enter 和 Shift + Enter

- Enter：提交消息。
- Shift + Enter：在输入框中换行。

这是通过 `keydown` 事件实现的。

## 8. 安全相关实现

### `escapeHTML()`

对任务标题等动态 HTML 内容进行转义，避免把外部字符串直接拼接成可执行 HTML。

### `textContent`

聊天消息通过 `textContent` 设置，不执行模型返回的 HTML。

需要注意：前端转义是防御措施，不代表可以取消后端权限检查。

## 9. 当前限制

- 使用同步 fetch 请求。
- Agent 执行期间不能同时提交第二个请求。
- 普通聊天记录暂存在浏览器页面中。
- 历史任务来自后端持久化存储。
- 没有 Markdown 渲染和代码高亮。
- 任务执行过程没有实时事件推送。

这些限制是第一版的主动简化，不影响普通聊天、任务执行和任务恢复的基本功能。
