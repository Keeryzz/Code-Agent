# Web 前端 CSS 样式说明

对应源码：`src/mini_agent/web/static/styles.css`

## 1. 模块职责

CSS 负责页面布局、颜色、消息样式、分组历史列表、任务详情和响应式适配，不包含 API 或 Agent 业务逻辑。

## 2. 页面布局

`.app-shell` 使用 Flexbox 将页面分成左侧 `.sidebar` 和右侧 `.main-panel`。主区域再分为顶部栏、可滚动工作区和底部输入区。

`:root` 定义全局颜色变量，便于统一调整主题。

## 3. 分组历史列表

`.history-groups` 是历史区域的滚动容器，内部包含两个 `.history-group`：

- 普通对话历史组；
- Coding Task 历史组。

`.history-group-title` 用于区分两组记录。`.history-item` 是一条历史记录容器，内部包含打开按钮、标题、类型/状态和删除按钮。`.selected` 用于突出当前选中记录。删除按钮在鼠标悬停或键盘聚焦时突出显示。

分组的目的在于让普通对话历史和任务历史在视觉与 DOM 结构上保持分离，避免用户把任务报告误认为普通聊天消息。

## 4. Markdown 内容

`.message-content` 和 `.markdown-content` 统一控制渲染后的 Markdown。标题、段落、列表、行内代码和代码块分别设置间距与字体。

代码块采用深色背景并允许横向滚动，避免长代码撑开页面。行内代码采用浅色背景。

CSS 只负责样式；真正的 HTML 安全转义由 `app.js` 的 `renderMarkdown()` 完成。

## 5. Coding Task 详情

`.task-history-messages` 显示任务请求和任务历史消息；`.task-report` 显示最近报告；`.task-steps`、`.step-item` 和 `.step-result` 展示执行步骤及结果。这些样式只应用于独立的任务详情面板，不用于普通聊天消息区。

## 6. 响应式设计

通过 `max-width: 760px` 和 `max-width: 520px` 调整窄屏布局。窄屏下侧栏压缩，历史列表保留滚动区域，隐藏非必要的删除按钮和状态区域。

## 7. 与其他文件的关系

- `index.html` 定义 CSS 类和页面元素；
- `app.js` 动态添加/移除 `.hidden`、`.selected` 等类，并分别填充两组历史；
- `styles.css` 决定这些类的显示效果。

因此，HTML 的 ID、JavaScript 选择器和 CSS 类名需要保持一致。
