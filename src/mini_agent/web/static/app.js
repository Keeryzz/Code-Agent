
const API_BASE = "/api";

const elements = {
    newChat: document.getElementById("new-chat-button"),
    chatMode: document.getElementById("chat-mode-button"),
    taskMode: document.getElementById("task-mode-button"),
    refreshTasks: document.getElementById("refresh-tasks-button"),
    taskList: document.getElementById("task-list"),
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
    currentTaskId: null,
    tasks: [],
};

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
        const replacements = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
        };
        return replacements[char];
    });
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
        const detail = data.detail || `HTTP ${response.status}`;
        throw new Error(detail);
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
    elements.connectionText.textContent = online
        ? "服务已连接"
        : "服务连接失败";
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
    elements.conversation.classList.toggle(
        "hidden",
        panel !== "conversation",
    );
    elements.taskDetail.classList.toggle(
        "hidden",
        panel !== "task",
    );
}

function setMode(mode) {
    state.mode = mode;

    elements.chatMode.classList.toggle("active", mode === "chat");
    elements.taskMode.classList.toggle("active", mode === "task");

    if (mode === "chat") {
        elements.pageTitle.textContent = "普通对话";
        elements.pageSubtitle.textContent =
            "与 Code Agent 讨论代码和项目问题";
        elements.input.placeholder = "输入问题，与 Agent 进行对话……";
    } else {
        elements.pageTitle.textContent = "Coding Task";
        elements.pageSubtitle.textContent =
            "让 Agent 规划任务并逐步执行";
        elements.input.placeholder =
            "描述一个需要 Agent 规划和执行的编程任务……";
    }

    if (elements.conversation.children.length === 0) {
        showPanel("welcome");
    } else {
        showPanel("conversation");
    }

    if (!state.busy) {
        setBusy(false);
    }
}

function addMessage(role, content) {
    const wrapper = document.createElement("div");
    wrapper.className = `message ${role}`;

    const avatar = role === "user" ? "你" : "AI";
    const label = role === "user" ? "你" : "Code Agent";

    wrapper.innerHTML = `
        <div class="message-avatar">${avatar}</div>
        <div>
            <div class="message-label">${label}</div>
            <div class="message-content"></div>
        </div>
    `;

    wrapper.querySelector(".message-content").textContent = content;
    elements.conversation.appendChild(wrapper);
    elements.conversation.scrollTop =
        elements.conversation.scrollHeight;

    return wrapper;
}

function addTypingIndicator() {
    const wrapper = document.createElement("div");
    wrapper.className = "typing-indicator";
    wrapper.textContent = "Code Agent 正在处理，请稍候……";
    elements.conversation.appendChild(wrapper);
    elements.conversation.scrollTop =
        elements.conversation.scrollHeight;
    return wrapper;
}

function getRequestSettings() {
    return {
        allow_file_writes: elements.allowWrites.checked,
        max_replans: Number(elements.maxReplans.value),
    };
}

function getTaskTitle(task) {
    return (
        task.user_request ||
        task.task ||
        task.description ||
        task.title ||
        task.task_id ||
        "未命名任务"
    );
}

function statusLabel(status) {
    const labels = {
        pending: "等待中",
        running: "执行中",
        completed: "已完成",
        failed: "失败",
        interrupted: "已中断",
        cancelled: "已取消",
    };
    return labels[String(status || "").toLowerCase()] || status || "未知";
}

async function loadTasks() {
    try {
        const data = await apiRequest("/tasks");
        state.tasks = Array.isArray(data.tasks) ? data.tasks : [];
        renderTaskList();
    } catch (error) {
        elements.taskList.innerHTML =
            `<div class="empty-hint">任务加载失败：${escapeHTML(error.message)}</div>`;
    }
}

function renderTaskList() {
    if (state.tasks.length === 0) {
        elements.taskList.innerHTML =
            '<div class="empty-hint">还没有历史任务</div>';
        return;
    }

    elements.taskList.innerHTML = state.tasks.map((task) => {
        const taskId = escapeHTML(task.task_id);
        const title = escapeHTML(getTaskTitle(task));
        const status = escapeHTML(statusLabel(task.status));
        const selected = task.task_id === state.currentTaskId
            ? "selected"
            : "";

        return `
            <button class="task-item ${selected}"
                    data-task-id="${taskId}">
                <span class="task-item-title">${title}</span>
                <span class="task-item-meta">
                    <span>${status}</span>
                    <span>${taskId.slice(0, 8)}</span>
                </span>
            </button>
        `;
    }).join("");

    elements.taskList.querySelectorAll("[data-task-id]").forEach((button) => {
        button.addEventListener("click", () => {
            openTask(button.dataset.taskId);
        });
    });
}

function canResume(status) {
    return ["interrupted", "failed", "pending"].includes(
        String(status || "").toLowerCase(),
    );
}

function renderTaskDetail(task) {
    const title = getTaskTitle(task);
    const status = statusLabel(task.status);
    const taskId = task.task_id || state.currentTaskId;
    const report = task.report || "";
    const steps = Array.isArray(task.steps) ? task.steps : [];

    const resumeButton = canResume(task.status)
        ? `<button id="resume-task-button" class="resume-button">
               恢复任务
           </button>`
        : "";

    const stepsHTML = steps.length
        ? `
            <div class="task-steps">
                <h3>执行步骤</h3>
                ${steps.map((step, index) => {
                    const description = typeof step === "string"
                        ? step
                        : step.description || JSON.stringify(step);
                    const stepStatus = typeof step === "object"
                        ? statusLabel(step.status)
                        : "";
                    return `
                        <div class="step-item">
                            <div>${index + 1}. ${escapeHTML(description)}</div>
                            <div class="step-meta">${escapeHTML(stepStatus)}</div>
                        </div>
                    `;
                }).join("")}
            </div>
        `
        : "";

    elements.taskDetail.innerHTML = `
        <div class="task-detail-header">
            <div>
                <div class="task-detail-title">${escapeHTML(title)}</div>
                <div class="task-detail-meta">
                    状态：${escapeHTML(status)}
                    · 任务 ID：${escapeHTML(taskId)}
                </div>
            </div>
            ${resumeButton}
        </div>

        <h3>任务报告</h3>
        <div class="task-report">${escapeHTML(report || "暂无执行报告")}</div>
        ${stepsHTML}
    `;

    const resumeButtonElement =
        document.getElementById("resume-task-button");

    if (resumeButtonElement) {
        resumeButtonElement.addEventListener("click", resumeCurrentTask);
    }
}

async function openTask(taskId) {
    if (state.busy) {
        showToast("当前任务正在执行，请等待完成。");
        return;
    }

    try {
        const data = await apiRequest(`/tasks/${encodeURIComponent(taskId)}`);
        const task = data.task;

        state.currentTaskId = taskId;
        setMode("task");
        renderTaskDetail(task);
        showPanel("task");
        renderTaskList();
    } catch (error) {
        showToast(`无法读取任务：${error.message}`);
    }
}

async function sendChat(message) {
    const userMessage = addMessage("user", message);
    const typing = addTypingIndicator();

    try {
        const settings = getRequestSettings();
        const data = await apiRequest("/chat", {
            method: "POST",
            body: JSON.stringify({
                message,
                allow_file_writes: settings.allow_file_writes,
            }),
        });

        typing.remove();
        addMessage("assistant", data.response || "Agent 没有返回内容。");
    } catch (error) {
        typing.remove();
        addMessage("assistant", `请求失败：${error.message}`);
        setConnection(false);
    }
}

async function createTask(message) {
    addMessage("user", message);
    const typing = addTypingIndicator();

    try {
        const settings = getRequestSettings();
        const data = await apiRequest("/tasks", {
            method: "POST",
            body: JSON.stringify({
                task: message,
                ...settings,
            }),
        });

        typing.remove();

        state.currentTaskId = data.task_id;
        const report = data.report || "任务已返回，但没有报告内容。";

        addMessage(
            "assistant",
            `任务状态：${statusLabel(data.status)}\n任务 ID：${data.task_id}\n\n${report}`,
        );

        await loadTasks();

        if (data.task) {
            renderTaskDetail({
                ...data.task,
                task_id: data.task_id,
                status: data.status,
                report: data.report,
            });
        }
    } catch (error) {
        typing.remove();
        addMessage("assistant", `任务执行失败：${error.message}`);
        setConnection(false);
    }
}

async function resumeCurrentTask() {
    if (!state.currentTaskId || state.busy) {
        return;
    }

    const confirmed = window.confirm(
        "确定恢复这个任务吗？恢复时会重新检查项目当前状态。",
    );

    if (!confirmed) {
        return;
    }

    setBusy(true, "正在恢复任务，请稍候……");

    try {
        const data = await apiRequest(
            `/tasks/${encodeURIComponent(state.currentTaskId)}/resume`,
            {
                method: "POST",
                body: JSON.stringify(getRequestSettings()),
            },
        );

        state.currentTaskId = data.task_id;
        renderTaskDetail({
            ...data.task,
            task_id: data.task_id,
            status: data.status,
            report: data.report,
        });

        await loadTasks();
        showPanel("task");
        showToast(`任务已返回：${statusLabel(data.status)}`);
    } catch (error) {
        showToast(`恢复任务失败：${error.message}`);
    } finally {
        setBusy(false);
    }
}

async function handleSubmit(event) {
    event.preventDefault();

    if (state.busy) {
        return;
    }

    const message = elements.input.value.trim();
    if (!message) {
        return;
    }

    elements.input.value = "";
    elements.conversation.innerHTML = "";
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

function startNewTask() {
    if (state.busy) {
        showToast("当前请求尚未完成，请稍候。");
        return;
    }

    state.currentTaskId = null;
    elements.conversation.innerHTML = "";
    elements.taskDetail.innerHTML = "";
    elements.input.value = "";

    setMode("task");
    showPanel("welcome");
    renderTaskList();
    elements.input.focus();
}

elements.form.addEventListener("submit", handleSubmit);

elements.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        elements.form.requestSubmit();
    }
});

elements.chatMode.addEventListener("click", () => setMode("chat"));
elements.taskMode.addEventListener("click", () => setMode("task"));
elements.newChat.addEventListener("click", startNewTask);
elements.refreshTasks.addEventListener("click", loadTasks);

async function initialize() {
    setMode("chat");
    await checkHealth();
    await loadTasks();
}

initialize();
