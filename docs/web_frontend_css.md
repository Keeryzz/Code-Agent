
# Web 前端 CSS 样式说明

对应源码：`src/mini_agent/web/static/styles.css`

## 1. 模块定位

`styles.css` 负责 Code Agent Web 页面外观和布局。

它不包含业务逻辑，也不参与 API 通信。

主要负责：

- 页面整体布局
- 左侧导航栏
- 聊天消息样式
- 任务详情样式
- 输入区域
- 执行设置
- 移动端布局

## 2. CSS 变量

文件开头使用 `:root` 定义全局颜色：

```css
:root {
    --sidebar: #111827;
    --primary: #2563eb;
    --border: #e5e7eb;
    --muted: #6b7280;
}
```

CSS 自定义属性可以在多个选择器中重复使用。

如果以后需要统一修改主题色，只需要调整变量。

## 3. 整体布局

### `.app-shell`

使用 Flexbox 把页面分为：

- `.sidebar`
- `.main-panel`

侧边栏固定宽度，主工作区占用剩余空间。

### `.main-panel`

内部也是 Flex 布局：

- `.topbar`
- `.workspace`
- `.composer-section`

工作区占据剩余高度，输入区域保持在页面底部。

## 4. 聊天消息布局

`.message` 使用 Flexbox 布局。

`.message.user` 使用 `flex-direction: row-reverse`，让用户消息显示在右侧。

`.message-content` 使用：

```css
white-space: pre-wrap;
overflow-wrap: anywhere;
```

前者保留换行，后者避免很长的字符串撑破聊天区域。

## 5. 任务详情

任务详情由以下类控制：

- `.task-detail-panel`
- `.task-detail-header`
- `.task-report`
- `.task-steps`
- `.step-item`

报告区域使用 `white-space: pre-wrap`，保留 Agent 返回文本中的换行。

## 6. 执行设置和输入框

`.settings-row` 使用 Flexbox 排列写入授权和重规划次数。

`.composer` 是输入框容器。

`:focus-within` 可以在输入框或其子元素获得焦点时改变外层边框，提供交互反馈。

## 7. 状态样式

`.hidden` 用于切换欢迎页、聊天区和任务详情。

`.status-dot`、`.online`、`.offline` 用于显示后端连接状态。

`.selected` 用于标记当前选中的历史任务。

这些类由 JavaScript 动态添加或移除。

## 8. 响应式设计

文件使用两个媒体查询：

- `max-width: 760px`
- `max-width: 520px`

屏幕变窄时：

- 减小侧边栏宽度。
- 调整主区域间距。
- 欢迎页卡片改为单列。
- 隐藏部分非核心导航信息。

第一版优先保证桌面端体验，移动端提供基本适配。

## 9. 样式与逻辑的分工

CSS 只决定元素如何显示。

例如：

```javascript
elements.welcome.classList.add("hidden");
```

负责改变元素的 class。

```css
.hidden {
    display: none !important;
}
```

负责决定添加该 class 后元素不再显示。

这体现了前端常见的职责分离：

- HTML：结构
- CSS：表现
- JavaScript：交互
