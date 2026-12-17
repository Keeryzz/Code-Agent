const API_BASE = "/api";
const LAST_OPENED_KEY = "code-agent-last-conversation";

const elements = {
    newChat: document.getElementById("new-chat-button"),
    chatMode: document.getElementById("chat-mode-button"),
    taskMode: document.getElementById("task-mode-button"),
    refreshHistory: document.getElementById("refresh-history-button"),
    historyList: document.getElementById("history-list"),
    chatHistoryList: document.getElementById("chat-history-list"),
    taskHistoryList: document.getElementById("task-history-list"),
    pageTitle: document.getElementById("page-title"),
    pageSubtitle: document.getElementById("page-subtitle"),
    welcome: document.getElementById("welcome-panel"),
    conversation: document.getElementById("conversation"),
    taskDetail: document.getElementById("task-detail-panel"),
    form: document.getElementById("composer-form"),
    input: document.getElementById("message-input"),
    send: document.getElementById("send-button"),
    allowWrites: document.getElementById("allow-file-writes"),
    maxReplans: document.getElementById("max-replans"),
    composerHint: document.getElementById("composer-hint"),
    connectionDot: document.getElementById("connection-dot"),
    connectionText: document.getElementById("connection-text"),
    toast: document.getElementById("toast"),
};

const state = {
    mode: "chat",
    busy: false,
    currentConversationId: null,
    currentConversationType: null,
    conversations: [],
};

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    })[char]);
}

function renderInlineMarkdown(value) {
    let text = escapeHTML(value);
    const codeSpans = [];

    // 先提取行内代码，使用不含 Markdown 特殊字符的占位符
    text = text.replace(/`([^`\n]+)`/g, (_match, code) => {
        const token = `\u0000CODE${codeSpans.length}\u0000`;
        codeSpans.push(`<code>${code}</code>`);
        return token;
    });

    // 只处理普通文本中的 Markdown 格式
    text = text
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/__(.+?)__/g, "<strong>$1</strong>")
        .replace(/\*(.+?)\*/g, "<em>$1</em>")
        .replace(/_(.+?)_/g, "<em>$1</em>");

    // 最后恢复行内代码
    return text.replace(/\u0000CODE(\d+)\u0000/g, (_match, index) => {
        return codeSpans[Number(index)];
    });
}

function renderMarkdown(value) {
    const source = String(value ?? "").replace(/\r\n?/g, "\n");
    const lines = source.split("\n");
    const output = [];
    let paragraph = [];
    let listItems = [];
    let listType = null;
    let codeLines = null;
    let codeLanguage = "";

    const flushParagraph = () => {
        if (paragraph.length) {
            output.push(`<p>${paragraph.map(renderInlineMarkdown).join("<br>")}</p>`);
            paragraph = [];
        }
    };

    const flushList = () => {
        if (!listItems.length) return;
        const tag = listType === "ol" ? "ol" : "ul";
        output.push(`<${tag}>${listItems.map((item) => `<li>${renderInlineMarkdown(item)}</li>`).join("")}</${tag}>`);
        listItems = [];
        listType = null;
    };

    for (const line of lines) {
        const fence = line.match(/^\s*```\s*([\w+-]*)\s*$/);

        if (fence && codeLines === null) {
            flushParagraph();
            flushList();
            codeLines = [];
            codeLanguage = fence[1];
            continue;
        }

        if (/^\s*```\s*$/.test(line) && codeLines !== null) {
            const languageClass = codeLanguage ? ` class="language-${escapeHTML(codeLanguage)}"` : "";
            output.push(`<pre><code${languageClass}>${escapeHTML(codeLines.join("\n"))}</code></pre>`);
            codeLines = null;
            codeLanguage = "";
            continue;
        }

        if (codeLines !== null) {
            codeLines.push(line);
            continue;
        }

        if (!line.trim()) {
            flushParagraph();
            flushList();
            continue;
        }

        const heading = line.match(/^\s*(#{1,6})\s+(.+)$/);

        if (heading) {
            flushParagraph();
            flushList();
            const level = heading[1].length;
            output.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
            continue;
        }

        const unordered = line.match(/^\s*[-*+]\s+(.+)$/);
        const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);

        if (unordered || ordered) {
            flushParagraph();
            const nextType = ordered ? "ol" : "ul";

            if (listType && listType !== nextType) flushList();

            listType = nextType;
            listItems.push((unordered || ordered)[1]);
            continue;
        }

        flushList();
        paragraph.push(line);
    }

    if (codeLines !== null) {
        output.push(`<pre><code>${escapeHTML(codeLines.join("\n"))}</code></pre>`);
    }

    flushParagraph();
    flushList();

    return output.join("");
}

async function apiRequest(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {}),
        },
    });

    let data;

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(data.detail || `HTTP ${response.status}`);
    }

    return data;
}

function showToast(message) {
    elements.toast.textContent = message;
    elements.toast.classList.remove("hidden");

    window.clearTimeout(showToast.timer);

    showToast.timer = window.setTimeout(() => {
        elements.toast.classList.add("hidden");
    }, 4500);
}

function setConnection(online) {
    elements.connectionDot.classList.toggle("online", online);
    elements.connectionDot.classList.toggle("offline", !online);
    elements.connectionText.textContent = online ? "服务已连接" : "服务连接失败";
}

async function checkHealth() {
    try {
        await apiRequest("/health");
        setConnection(true);
    } catch {
        setConnection(false);
    }
}

function setBusy(busy, hint = "") {
    state.busy = busy;
    elements.send.disabled = busy;
    elements.input.disabled = busy;
    elements.send.textContent = busy ? "执行中…" : "发送 ↑";

    elements.composerHint.textContent = hint || (
        state.mode === "task"
            ? "Coding Task 执行期间请稍候"
            : "Enter 发送，Shift + Enter 换行"
    );
}

function showPanel(panel) {
    elements.welcome.classList.toggle("hidden", panel !== "welcome");
    elements.conversation.classList.toggle("hidden", panel !== "conversation");
    elements.taskDetail.classList.toggle("hidden", panel !== "task");
}

function setMode(mode) {
    state.mode = mode;

    elements.chatMode.classList.toggle("active", mode === "chat");
    elements.taskMode.classList.toggle("active", mode === "task");

    if (mode === "chat") {
        elements.pageTitle.textContent = "普通对话";
        elements.pageSubtitle.textContent = "与 Code Agent 讨论代码和项目问题";
        elements.input.placeholder = "输入问题，与 Agent 进行对话……";
    } else {
        elements.pageTitle.textContent = "Coding Task";
        elements.pageSubtitle.textContent = "让 Agent 规划任务并逐步执行";
        elements.input.placeholder = "描述一个需要 Agent 规划和执行的编程任务……";
    }

    if (!state.currentConversationId) showPanel("welcome");

    if (!state.busy) setBusy(false);
}

function addMessage(role, content, timestamp = null) {
    const wrapper = document.createElement("div");

    wrapper.className = `message ${role === "user" ? "user" : "assistant"}`;

    const avatar = role === "user" ? "你" : "AI";
    const label = role === "user" ? "你" : "Code Agent";

    wrapper.innerHTML = `
        <div class="message-avatar">${avatar}</div>
        <div class="message-body">
            <div class="message-label">${label}</div>
            <div class="message-content"></div>
            ${timestamp ? `<div class="message-time">${escapeHTML(formatTime(timestamp))}</div>` : ""}
        </div>`;

    wrapper.querySelector(".message-content").innerHTML = renderMarkdown(content);

    elements.conversation.appendChild(wrapper);
    elements.conversation.scrollTop = elements.conversation.scrollHeight;

    return wrapper;
}

function addTypingIndicator() {
    const wrapper = document.createElement("div");

    wrapper.className = "typing-indicator";
    wrapper.textContent = "Code Agent 正在处理，请稍候……";

    elements.conversation.appendChild(wrapper);
    elements.conversation.scrollTop = elements.conversation.scrollHeight;

    return wrapper;
}

function formatTime(value) {
    if (!value) return "";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "";

    return date.toLocaleString("zh-CN", {
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function getRequestSettings() {
    return {
        allow_file_writes: elements.allowWrites.checked,
        max_replans: Number(elements.maxReplans.value),
    };
}

function statusLabel(status) {
    const labels = {
        planned: "待执行",
        pending: "等待中",
        running: "执行中",
        completed: "已完成",
        failed: "失败",
        interrupted: "已中断",
        cancelled: "已取消",
    };

    return labels[String(status || "").toLowerCase()] || status || "未知";
}

function renderHistoryItems(items, target, emptyText) {
    if (!items.length) {
        target.innerHTML = `<div class="empty-hint">${escapeHTML(emptyText)}</div>`;
        return;
    }

    target.innerHTML = items.map((item) => {
        const id = escapeHTML(item.id);
        const title = escapeHTML(item.title || "未命名记录");
        const isTask = item.type === "task";
        const meta = isTask ? statusLabel(item.status) : "对话";
        const selected = item.id === state.currentConversationId ? "selected" : "";
        const type = isTask ? "Coding Task" : "普通对话";

        return `
            <div class="history-item ${selected}" data-history-id="${id}">
                <button class="history-open" type="button" data-open-id="${id}" title="打开历史记录">
                    <span class="history-item-title">${title}</span>
                    <span class="history-item-meta"><span>${type}</span><span>${escapeHTML(meta)}</span></span>
                </button>
                <button class="history-delete" type="button" data-delete-id="${id}" aria-label="删除${title}" title="删除历史">×</button>
            </div>`;
    }).join("");
}

function renderHistoryList() {
    const chats = state.conversations.filter((item) => item.type !== "task");
    const tasks = state.conversations.filter((item) => item.type === "task");

    // 两种记录分别渲染到独立容器，避免任务状态和报告进入普通聊天历史。
    renderHistoryItems(chats, elements.chatHistoryList, "还没有普通对话");
    renderHistoryItems(tasks, elements.taskHistoryList, "还没有 Coding Task");
}

async function loadHistory({ restoreLast = false } = {}) {
    try {
        const data = await apiRequest("/conversations");

        state.conversations = Array.isArray(data.conversations)
            ? data.conversations
            : [];

        renderHistoryList();

        if (restoreLast && !state.currentConversationId) {
            const savedId = window.localStorage.getItem(LAST_OPENED_KEY);

            if (savedId && state.conversations.some((item) => item.id === savedId)) {
                await openConversation(savedId, { updateStorage: false });
            }
        }
    } catch (error) {
        elements.historyList.innerHTML = `
            <div class="empty-hint">
                历史记录加载失败：${escapeHTML(error.message)}
            </div>`;
    }
}

function renderConversationMessages(messages) {
    elements.conversation.innerHTML = "";

    for (const message of messages || []) {
        if (!message || !["user", "assistant"].includes(message.role)) continue;

        addMessage(
            message.role,
            message.content || "",
            message.timestamp
        );
    }
}

function renderTaskDetail(task) {
    const title = task.title || task.user_request || task.goal || "未命名任务";
    const status = statusLabel(task.status);
    const taskId = task.task_id || state.currentConversationId || "";
    const steps = Array.isArray(task.steps) ? task.steps : [];
    const report = task.report || "";

    const resumeButton = ["interrupted", "failed", "pending", "planned"].includes(
        String(task.status || "").toLowerCase()
    )
        ? '<button id="resume-task-button" class="resume-button" type="button">恢复任务</button>'
        : "";

    const stepsHTML = steps.length ? `
        <div class="task-steps">
            <h3>执行步骤</h3>
            ${steps.map((step, index) => {
                const description = typeof step === "string"
                    ? step
                    : (step.description || `步骤 ${index + 1}`);

                const result = typeof step === "object"
                    ? (step.result || "")
                    : "";

                const stepStatus = typeof step === "object"
                    ? statusLabel(step.status)
                    : "";

                return `
                    <div class="step-item">
                        <div class="step-heading">
                            <strong>${index + 1}. ${escapeHTML(description)}</strong>
                            <span>${escapeHTML(stepStatus)}</span>
                        </div>
                        ${result ? `
                            <div class="step-result markdown-content">
                                ${renderMarkdown(result)}
                            </div>
                        ` : ""}
                    </div>`;
            }).join("")}
        </div>`
        : "";

    elements.taskDetail.innerHTML = `
        <div class="task-detail-header">
            <div>
                <div class="task-detail-title">${escapeHTML(title)}</div>
                <div class="task-detail-meta">
                    状态：${escapeHTML(status)} · 任务 ID：${escapeHTML(taskId)}
                </div>
            </div>
            ${resumeButton}
        </div>

        <div class="task-history-messages" id="task-history-messages"></div>

        <h3>最近任务报告</h3>
        <div class="task-report markdown-content">
            ${renderMarkdown(report || "暂无执行报告")}
        </div>

        ${stepsHTML}`;

    const messageContainer = document.getElementById("task-history-messages");
    const messages = Array.isArray(task.messages) ? task.messages : [];

    for (const message of messages) {
        if (!message || !["user", "assistant"].includes(message.role)) continue;

        const item = document.createElement("div");

        item.className = `task-message ${message.role}`;

        item.innerHTML = `
            <div class="task-message-label">
                ${message.role === "user" ? "任务请求" : "历史报告"}
            </div>
            <div class="markdown-content">
                ${renderMarkdown(message.content || "")}
            </div>`;

        messageContainer.appendChild(item);
    }

    const resume = document.getElementById("resume-task-button");

    if (resume) {
        resume.addEventListener("click", resumeCurrentTask);
    }
}

async function openConversation(conversationId, { updateStorage = true } = {}) {
    if (state.busy) {
        showToast("当前请求正在执行，请稍候。");
        return;
    }

    try {
        const data = await apiRequest(
            `/conversations/${encodeURIComponent(conversationId)}`
        );

        const record = data.conversation;

        state.currentConversationId = conversationId;

        state.currentConversationType = record.type || (
            conversationId.startsWith("chat-") ? "chat" : "task"
        );

        if (updateStorage) {
            window.localStorage.setItem(LAST_OPENED_KEY, conversationId);
        }

        if (state.currentConversationType === "task") {
            setMode("task");
            renderTaskDetail(record);
            showPanel("task");
        } else {
            setMode("chat");
            renderConversationMessages(record.messages || []);
            showPanel(record.messages?.length ? "conversation" : "welcome");
        }

        renderHistoryList();
    } catch (error) {
        showToast(`无法读取历史记录：${error.message}`);
    }
}

async function deleteConversation(conversationId) {
    const item = state.conversations.find(
        (entry) => entry.id === conversationId
    );

    const title = item?.title || "这条历史记录";

    if (!window.confirm(
        `确定删除「${title}」吗？\n只会删除历史记录，不会撤销 Agent 对项目文件的修改。`
    )) {
        return;
    }

    try {
        await apiRequest(
            `/conversations/${encodeURIComponent(conversationId)}`,
            { method: "DELETE" }
        );

        if (state.currentConversationId === conversationId) {
            state.currentConversationId = null;
            state.currentConversationType = null;

            window.localStorage.removeItem(LAST_OPENED_KEY);

            elements.conversation.innerHTML = "";
            elements.taskDetail.innerHTML = "";

            showPanel("welcome");
        }

        await loadHistory();

        showToast("历史记录已删除。");
    } catch (error) {
        showToast(`删除失败：${error.message}`);
    }
}

async function sendChat(message) {
    const typing = addTypingIndicator();

    try {
        const data = await apiRequest("/chat", {
            method: "POST",
            body: JSON.stringify({
                message,
                conversation_id: state.currentConversationId,
                allow_file_writes: elements.allowWrites.checked,
            }),
        });

        typing.remove();

        state.currentConversationId = data.conversation_id;
        state.currentConversationType = "chat";

        if (data.conversation_id) {
            window.localStorage.setItem(
                LAST_OPENED_KEY,
                data.conversation_id
            );
        }

        addMessage("user", message);
        addMessage("assistant", data.response || "Agent 没有返回内容。");

        if (data.title) {
            elements.pageTitle.textContent = data.title;
        }

        await loadHistory();
    } catch (error) {
        typing.remove();

        addMessage("user", message);
        addMessage("assistant", `请求失败：${error.message}`);

        await loadHistory();

        setConnection(false);
    }
}

async function createTask(message) {
    const typing = addTypingIndicator();

    try {
        const data = await apiRequest("/tasks", {
            method: "POST",
            body: JSON.stringify({
                task: message,
                ...getRequestSettings()
            }),
        });

        typing.remove();

        state.currentConversationId = data.task_id;
        state.currentConversationType = "task";

        window.localStorage.setItem(
            LAST_OPENED_KEY,
            data.task_id
        );

        await loadHistory();

        if (data.task) {
            renderTaskDetail({
                ...data.task,
                task_id: data.task_id,
                status: data.status,
                report: data.report
            });
        }

        showPanel("task");
    } catch (error) {
        typing.remove();

        addMessage("user", message);
        addMessage("assistant", `任务执行失败：${error.message}`);

        showPanel("conversation");
        setConnection(false);
    }
}

async function resumeCurrentTask() {
    if (!state.currentConversationId || state.busy) return;

    if (!window.confirm(
        "确定恢复这个任务吗？恢复时会重新检查项目当前状态。"
    )) {
        return;
    }

    setBusy(true, "正在恢复任务，请稍候……");

    try {
        const data = await apiRequest(
            `/tasks/${encodeURIComponent(state.currentConversationId)}/resume`,
            {
                method: "POST",
                body: JSON.stringify(getRequestSettings()),
            }
        );

        await loadHistory();

        const detail = await apiRequest(
            `/conversations/${encodeURIComponent(data.task_id)}`
        );

        state.currentConversationId = data.task_id;
        state.currentConversationType = "task";

        window.localStorage.setItem(
            LAST_OPENED_KEY,
            data.task_id
        );

        renderTaskDetail(detail.conversation);
        showPanel("task");
        renderHistoryList();

        showToast(`任务已返回：${statusLabel(data.status)}`);
    } catch (error) {
        showToast(`恢复任务失败：${error.message}`);
    } finally {
        setBusy(false);
    }
}

async function handleSubmit(event) {
    event.preventDefault();

    if (state.busy) return;

    const message = elements.input.value.trim();

    if (!message) return;

    elements.input.value = "";

    showPanel("conversation");

    setBusy(true, "Agent 正在处理请求，请稍候……");

    try {
        if (state.mode === "chat") {
            await sendChat(message);
        } else {
            await createTask(message);
        }
    } finally {
        setBusy(false);
        elements.input.focus();
    }
}

function startNewConversation() {
    if (state.busy) {
        showToast("当前请求尚未完成，请稍候。");
        return;
    }

    state.currentConversationId = null;
    state.currentConversationType = null;

    window.localStorage.removeItem(LAST_OPENED_KEY);

    elements.conversation.innerHTML = "";
    elements.taskDetail.innerHTML = "";
    elements.input.value = "";

    setMode("chat");
    showPanel("welcome");

    renderHistoryList();

    elements.input.focus();
}

elements.form.addEventListener("submit", handleSubmit);

elements.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        elements.form.requestSubmit();
    }
});

elements.chatMode.addEventListener("click", () => {
    if (state.currentConversationType === "task") {
        startNewConversation();
    } else {
        setMode("chat");
    }
});

elements.taskMode.addEventListener("click", () => {
    state.currentConversationId = null;
    state.currentConversationType = null;

    setMode("task");
    showPanel("welcome");

    renderHistoryList();
});

elements.newChat.addEventListener("click", startNewConversation);

elements.refreshHistory.addEventListener("click", () => loadHistory());

elements.historyList.addEventListener("click", (event) => {
    const deleteButton = event.target.closest("[data-delete-id]");

    if (deleteButton) {
        event.stopPropagation();
        deleteConversation(deleteButton.dataset.deleteId);
        return;
    }

    const openButton = event.target.closest("[data-open-id]");

    if (openButton) {
        openConversation(openButton.dataset.openId);
    }
});

async function initialize() {
    setMode("chat");

    await checkHealth();

    await loadHistory({ restoreLast: true });
}

initialize();