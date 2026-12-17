# Web 前端页面结构说明

对应源码：`src/mini_agent/web/static/index.html`

## 1. 模块职责

`index.html` 是 Code Agent 的浏览器入口，定义左侧工作区导航、分组历史记录、主工作区、欢迎页、聊天消息区域、任务详情区域和底部输入区。

HTML 只负责结构；`styles.css` 负责外观；`app.js` 负责交互和 API 通信。

## 2. 页面结构

页面分为两个主要区域：

### Sidebar

包含品牌区、新建对话按钮、普通对话/Coding Task 模式切换、分组历史列表和服务连接状态。

历史列表由一个外层 `history-list` 容器组织，并分成两个互不混用的区域：

- `chat-history-list`：只显示普通对话历史；
- `task-history-list`：只显示 Coding Task 历史。

两组记录可以同时存在，但任务标题、状态和删除入口不会出现在普通对话历史分组中。刷新按钮仍然刷新后端统一历史数据。

### Main Panel

包含顶部标题、欢迎页面、普通消息区域、Coding Task 详情和输入区。

三个主要内容面板分别是：

- `welcome-panel`；
- `conversation`：只用于日常聊天消息；
- `task-detail-panel`：只用于任务状态、步骤和报告。

JavaScript 通过 `hidden` 类控制显示哪一个面板。

## 3. 关键元素 ID

| ID | 用途 |
|---|---|
| `new-chat-button` | 新建普通对话 |
| `chat-mode-button` | 切换普通对话模式 |
| `task-mode-button` | 切换 Coding Task 模式 |
| `refresh-history-button` | 刷新历史记录 |
| `history-list` | 历史分组的外层容器 |
| `chat-history-list` | 普通对话历史列表 |
| `task-history-list` | Coding Task 历史列表 |
| `conversation` | 普通对话消息显示区 |
| `task-detail-panel` | 任务详情显示区 |
| `allow-file-writes` | 本次请求的文件写入授权 |
| `max-replans` | 最大重规划次数 |
| `message-input` | 用户输入 |
| `composer-form` | 消息提交表单 |

这些 ID 必须与 `app.js` 中的 `document.getElementById()` 一致。

## 4. 页面脚本与样式加载

页面通过 `/static/styles.css` 加载样式，通过 `/static/app.js` 加载交互逻辑。`defer` 确保 HTML 解析完成后再执行脚本。

项目使用原生 HTML/CSS/JavaScript，不需要额外的前端构建工具或 Node.js 依赖。

## 5. 安全注意事项

HTML 不承载权限控制。用户可以修改浏览器请求，因此后端仍必须验证输入和文件写入权限。模型回复由 JavaScript 的轻量 Markdown 渲染器先转义 HTML，再转换允许的 Markdown 语法，不能直接把模型原始内容当 HTML 使用。

## 6. 当前限制

页面没有实时任务事件推送；Coding Task 执行期间浏览器等待 HTTP 响应。窄屏下侧栏会压缩，桌面端仍是主要使用布局。
