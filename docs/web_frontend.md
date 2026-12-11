
# Web 前端页面结构说明

对应源码：`src/mini_agent/web/static/index.html`

## 1. 模块定位

`index.html` 是 Code Agent 的 Web 前端入口页面。

它负责定义浏览器中可以看到的页面结构，包括：

- 左侧导航栏
- 新建任务入口
- 普通对话和 Coding Task 模式
- 历史任务列表
- 聊天消息区域
- 任务详情区域
- 文件写入授权选项
- 最大重规划次数设置
- 消息输入框和发送按钮

HTML 只负责页面结构，不负责 Agent 的业务逻辑。

## 2. 为什么采用原生 HTML

当前项目的重点是先完成一个可以实际使用的 Coding Agent。

采用原生 HTML、CSS 和 JavaScript 有几个好处：

1. 不需要安装 Node.js。
2. 不需要 React 或 Vue 的构建流程。
3. 不需要额外的前端依赖。
4. FastAPI 可以直接提供静态文件。
5. 页面交互逻辑可以直接阅读和理解。

对于当前规模的本地工具，这种方式足够使用。

## 3. 页面结构

页面主要分为两个区域。

### 3.1 Sidebar

左侧导航栏包含：

- Code Agent 品牌区域
- 新建任务按钮
- 普通对话入口
- Coding Task 入口
- 历史任务列表
- 服务连接状态

历史任务列表由 JavaScript 调用 `GET /api/tasks` 后动态生成。

### 3.2 Main Panel

主工作区包含：

- 顶部标题栏
- 欢迎页面
- 对话消息区域
- 任务详情区域
- 输入框
- 执行设置

三个主要内容区域通过 `hidden` 类切换显示：

- `welcome-panel`
- `conversation`
- `task-detail-panel`

这样不需要在每次切换页面时重新加载整个 HTML。

## 4. 关键 HTML 元素

| 元素 ID | 用途 |
|---|---|
| `new-chat-button` | 新建任务 |
| `chat-mode-button` | 切换普通对话 |
| `task-mode-button` | 切换 Coding Task |
| `task-list` | 显示历史任务 |
| `conversation` | 显示对话消息 |
| `task-detail-panel` | 显示任务详情 |
| `allow-file-writes` | 控制本次请求是否允许写文件 |
| `max-replans` | 设置最大重规划次数 |
| `message-input` | 用户输入 |
| `composer-form` | 处理消息提交 |

JavaScript 通过 `document.getElementById()` 获取这些元素。

因此，HTML 中的 ID 必须与 `app.js` 中使用的名称保持一致。

## 5. 执行设置

### 文件写入授权

```html
<input type="checkbox" id="allow-file-writes">
```

没有设置 `checked`，因此默认关闭。

用户勾选后，前端才会把：

```json
{
  "allow_file_writes": true
}
```

传给后端。

真正的写入权限仍由 Agent 和工具注册表控制。前端复选框本身不具备安全控制能力。

### 最大重规划次数

```html
<select id="max-replans">
```

只允许选择 0、1、2，与 `TaskRunRequest` 和 `TaskResumeRequest` 的 Pydantic 校验范围保持一致。

## 6. 前端文件加载关系

页面通过：

```html
<link rel="stylesheet" href="/static/styles.css">
<script src="/static/app.js" defer></script>
```

加载样式和交互逻辑。

`defer` 表示 JavaScript 在 HTML 解析完成后执行，避免脚本运行时页面元素还没有创建。

## 7. 安全注意事项

前端不能被视为权限边界。

用户可以通过浏览器开发工具修改请求内容，因此：

- 后端必须再次验证请求字段。
- 写入权限必须由后端决定。
- API Key 不应返回到浏览器。
- 前端显示的任务状态不能替代后端持久化状态。

## 8. 当前限制

第一版采用同步 HTTP 请求：

- Agent 执行任务时，浏览器等待请求返回。
- 没有实时显示 Agent 内部步骤。
- 页面刷新后，普通对话的临时消息不会自动恢复。
- 历史 Coding Task 可以通过后端接口重新读取。

这些限制属于第一版范围，后续可以通过任务执行状态接口和 SSE 逐步改进。
