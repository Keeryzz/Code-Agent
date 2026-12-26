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
        const error = new Error(Array.isArray(data.detail) ? data.detail[0].msg : data.detail || "请求失败");
        error.status = response.status;
        throw error;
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
    document.querySelector(".sidebar").inert = busy;
    elements.allowWrites.disabled = elements.maxReplans.disabled = busy;
    document.body.classList.remove("drawer");
    el("skill-select").disabled = busy;
    el("compact").disabled = busy;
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

    if (role === "assistant") {
        const copy = document.createElement("button");
        copy.className = "copy";
        copy.textContent = "复制";
        wrapper.querySelector(".message-label").append(copy);
    }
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

function selectSkill(name) {
    const selector = el("skill-select");
    selector.value = name;
    const note = el("skill-description");
    note.textContent = selector.selectedOptions[0]?.dataset.description || "";
    note.hidden = !note.textContent;
}

async function loadSkills() {
    const selector = el("skill-select");
    try {
        const {skills} = await apiRequest("/skills");
        for (const skill of skills) {
            const option = new Option(skill.name, skill.name);
            option.dataset.description = skill.description;
            selector.add(option);
        }
        selector.onchange = () => selectSkill(selector.value);
    } catch {
        showToast("未能加载技能列表，仍可使用自动匹配或关闭技能");
    }
}

function getRequestSettings() {
    return {
        skill: el("skill-select").value,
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
        el("search").oninput();

        if (restoreLast && !state.currentConversationId) {
            const savedId = window.localStorage.getItem(LAST_OPENED_KEY);

            if (savedId && state.conversations.some((item) => item.id === savedId)) {
                await openConversation(savedId, { updateStorage: false });
            }
        }
    } catch (error) {
        elements.chatHistoryList.innerHTML = `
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
                        ${step.verification ? `<p class="verdict">验证 · ${escapeHTML(step.verification.note)}</p>` : ""}
                        ${step.error ? `<p class="error">${escapeHTML(step.error)}</p>` : ""}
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
        const trace = record.trace;
        if (trace?.length && Object.hasOwn(modes, trace[0]?.mode)) {
            displayJob({id: record.trace_id, events: trace, mode: trace[0].mode,
                status: trace.at(-1).status === "error" ? "error" : "done"});
        } else if (!jobId) clearActivity();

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
        el("search").oninput();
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

            clearActivity();
            showPanel("welcome");
        }

        await loadHistory();

        showToast("历史记录已删除。");
    } catch (error) {
        showToast(`删除失败：${error.message}`);
    }
}

const modes = {
    auto: ["自动选择", "根据描述选择对话、任务或修复，权限由你控制"],
    chat: ["普通对话", "讨论代码、查找文件，或继续上一轮对话"],
    task: ["Coding Task", "拆解目标、执行步骤并记录验证结果"],
    repair: ["修复与检查", "开启逐次审批后，可修改代码并运行编译与单元测试"],
    resume: ["恢复任务", "继续上次未完成的步骤"]
};
const el = id => document.getElementById(id);
const runKey = "code-agent-active-job";
let jobId = null;
let traceOpen = false;
let ticket = "";

// 模式 chat 对应旧版 "/chat" 的会话语义，执行统一走异步接口。
function setMode(mode) {
    state.mode = mode;
    if (!state.busy) setBusy(false);
    document.querySelectorAll("[data-mode]").forEach(button => {
        button.classList.toggle("active", button.dataset.mode === mode);
    });
    [elements.pageTitle.textContent, elements.pageSubtitle.textContent] = modes[mode];
    elements.input.placeholder = modes[mode][1] + "…";
    document.querySelector(".replan-setting").hidden = !["task","auto"].includes(mode);
}

function selectMode(mode) {
    if (state.busy) return;
    document.body.classList.remove("drawer");
    if (state.currentConversationType === "task" || mode === "task") {
        state.currentConversationId = null;
        state.currentConversationType = null;
        localStorage.removeItem(LAST_OPENED_KEY);
        elements.conversation.replaceChildren();
        clearActivity();
        showPanel("welcome");
        renderHistoryList();
    }
    setMode(mode);
    elements.input.focus();
}

function prefixLabel(prefix) {
    if (prefix.kind === "first") return "首次记录 · " + prefix.count + " 条消息";
    const change = {
        append: "追加 " + (prefix.count - prefix.previous) + " 条",
        changed: "从消息 [" + prefix.shared + "] 变化",
        shorter: "缩短 " + (prefix.previous - prefix.count) + " 条",
        same: "消息相同"
    };
    const parts = [change[prefix.kind], "共同前缀 " + prefix.shared + "/" + prefix.previous];
    if (prefix.system) parts.push("系统消息变化");
    if (prefix.instructions) parts.push("项目指令变化");
    if (prefix.tools) parts.push("工具定义变化");
    return parts.join(" · ");
}

function renderUsage(events) {
    const calls = events.filter(e => e.event === "llm" && e.metrics).map(e => e.metrics);
    el("usage").hidden = calls.length === 0;
    if (!calls.length) return;
    const {sums, rate, coverage} = calls.at(-1).summary;
    const number = value => Number.isFinite(value) ? value.toLocaleString("zh-CN") : "—";
    const percent = ratio => Number.isFinite(ratio) ? (ratio * 100).toFixed(1) + "%" : "—";
    const field = key => number(sums[key]) + (coverage[key] && coverage[key] < calls.length ? "*" : "");
    const ratio = coverage.hit ? percent(rate) : "未上报";
    const parts = ["本次 " + calls.length + " 次模型响应", "输入 " + field("input"),
        "输出 " + field("output"), "合计 " + field("total") + " Token", "缓存命中率 " + ratio];
    el("usage-summary").replaceChildren(...parts.map(text => {
        const span = document.createElement("span");
        span.textContent = text;
        return span;
    }));
    el("usage-detail").hidden = !traceOpen;
    el("cache-meter").hidden = rate == null;
    el("cache-meter").firstElementChild.style.width = (rate || 0) * 100 + "%";
    el("coverage").textContent = "缓存命中 " + field("hit") + " · 未命中 " + field("miss")
        + " · 缓存数据覆盖 " + (coverage.hit || 0) + "/" + calls.length
        + " 次。— 表示无数据或分母为零，* 表示部分统计。前缀按整条消息比较，编号从 0 开始。";
    el("usage-rows").replaceChildren(...calls.map(({usage, prefix}, i) => {
        const tr = document.createElement("tr");
        const measured = usage.hit + usage.miss;
        const cells = [i + 1, number(usage.input), number(usage.output), number(usage.total),
            number(usage.hit), number(usage.miss), percent(measured ? usage.hit / measured : null),
            prefixLabel(prefix)];
        for (const value of cells) tr.insertCell().textContent = value;
        return tr;
    }));
    const scroll = el("usage-rows").closest(".usage-scroll");
    scroll.scrollTop = scroll.scrollHeight;
}

function contextBar(events) {
    const latest = [...events].reverse().find(e => e.context)?.context;
    el("context-status").hidden = !latest;
    if (!latest) return;
    const data = latest;
    const pct = 100 * data.used / data.window;
    const tools = ["list_files","search_files","read_file","write_file","get_file_diff","restore_file","run_command"];
    const ended = events.filter(e => tools.includes(e.event) && ["ok","error"].includes(e.status));
    const error = [...events].reverse().find(e => e.status === "error" || e.status === "failed");
    const items = [data.step ? "步骤 " + data.step + "/" + data.steps : null,
        "轮次 " + data.round + "/" + data.limit, "工具 " + ended.length + " 次",
        "本轮已改 " + data.changed + " 个文件", data.writes ? "写入需审批" : "只读",
        error ? "最近失败 " + error.event : null];
    el("context-stats").textContent = items.filter(Boolean).join("　·　");
    el("budget-bar").value = pct;
    el("budget-bar").classList.toggle("high", pct >= 80);
    el("budget-text").textContent = "估算 " + data.used.toLocaleString() + " / " +
        data.window.toLocaleString() + " Token · " + pct.toFixed(1) + "%";
    el("compression-info").textContent = "输出预留 " + data.reserve.toLocaleString() +
        (data.saved ? " · 整理 " + data.folded + " 轮 · 约节省 " + data.saved.toLocaleString() + " Token" : "");
}

function clearActivity() {
    el("context-status").hidden = true;
    el("usage").hidden = true;
    el("activity").classList.add("hidden");
    el("events").replaceChildren();
    el("events").classList.add("hidden");
    el("events").dataset.version = "";
    traceOpen = false;
    el("trace-toggle").setAttribute("aria-expanded", "false");
}

function displayJob(job) {
    const label = {ready:"已构建", selected:"已加载", start:"开始", end:"结束", ok:"成功", error:"失败", warning:"重复调用",
        passed:"检查通过", failed:"检查失败", unverified:"待人工确认", waiting:"等待审批",
        approved:"已批准", denied:"已拒绝", stopped:"已停止"};
    const names = {context:"上下文", skill:"技能", run:"运行", llm:"模型调用", step:"步骤", verify:"验证",
        approval:"文件审批", loop:"循环检测", replan:"重新规划"};
    const events = job.events;
    const last = events.at(-1);
    const active = events.find(row => row.skill)?.skill;
    const activity = row => (names[row.event] || row.event) +
        (row.event === "skill" ? " " + row.skill : "") +
        (row.step ? " " + row.step : "") + " · " + (label[row.status] || row.status);
    el("activity").classList.remove("hidden");
    el("stop").hidden = job.status !== "running";
    const status = {done:"执行结束", stopped:"已停止", error:"执行失败"};
    el("progress").textContent = modes[job.mode][0] +
        (active ? " · " + active : "") + "　" +
        (status[job.status] || (last ? activity(last) : "连接中")) +
        "　·　" + (Number(last?.elapsed_ms || 0)/1000).toFixed(1) + " s";
    if (el("events").dataset.version !== job.id + events.length) {
        contextBar(events);
        renderUsage(events);
        el("events").dataset.version = job.id + events.length;
        el("events").replaceChildren(...events.map(row => {
            const li = document.createElement("li");
            li.textContent = (row.elapsed_ms/1000).toFixed(2) + "s　" + activity(row)
                + (row.duration_ms ? "　" + row.duration_ms + " ms" : "");
            return li;
        }));
        el("events").scrollTop = el("events").scrollHeight;
    }
    const change = job.approval;
    if (!change) {
        el("approval").close();
        ticket = "";
    } else if (ticket !== change.ticket) {
        ticket = change.ticket;
        el("target").textContent = change.tool + " · " + change.action + " " + change.path;
        el("diff").textContent = change.diff || "无文本差异";
        el("approval").showModal();
    }
}

async function decide(allow) {
    try {
        await apiRequest("/jobs/" + jobId + "/decision", {
            method:"POST", body:JSON.stringify({ticket, allow})
        });
        el("approval").close();
    } catch (error) {
        showToast("提交失败，请重试 · " + error.message);
    }
}

async function execute(message, mode, existing=null) {
    setBusy(true, "执行中，可查看执行记录或停止");
    let finished = false;
    let job;
    clearActivity();
    const indicator = addTypingIndicator();
    try {
        if (existing) jobId = existing;
        else {
            const started = await apiRequest("/jobs", {method:"POST",
                body:JSON.stringify({message, mode, conversation_id: state.currentConversationId,
                    ...getRequestSettings()})});
            jobId = started.id;
            sessionStorage.setItem(runKey, jobId);
        }
        let errors = 0;
        while (true) {
            try {
                job = await apiRequest("/jobs/" + jobId);
                errors = 0;
            } catch (error) {
                if (error.status === 404) finished = true;
                if (finished || ++errors >= 4) throw error;
                await new Promise(resolve => setTimeout(resolve, 1200));
                continue;
            }
            displayJob(job);
            if (job.status !== "running") break;
            await new Promise(resolve => setTimeout(resolve, 500));
        }
        finished = true;
        if (job.error) throw new Error(job.error);
    } catch (error) {
        if (!existing && mode !== "resume") elements.input.value = message;
        const hint = jobId && !finished ? "连接中断，刷新可重新连接。 " : "";
        showToast(hint + error.message);
    } finally {
        indicator.remove();
        el("approval").close();
        el("diff").textContent = "";
        el("target").textContent = "";
        elements.allowWrites.checked = false;
        setBusy(false);
        if (finished) {
            sessionStorage.removeItem(runKey);
            jobId = null;
            await loadHistory();
            const id = job?.result?.task_id || job?.result?.conversation_id;
            if (id) {
                await openConversation(id);
                if (["repair","auto"].includes(mode) && !job.result.task_id) setMode(mode);
                const ws = document.querySelector(".workspace");
                ws.scrollTop = job.result.task_id ? 0 : ws.scrollHeight;
            }
        }
        elements.input.focus();
    }
}

async function resumeCurrentTask() {
    if (!state.busy && state.currentConversationId && window.confirm("继续这个任务？")) {
        await execute("继续任务", "resume");
    }
}

async function compactCurrent() {
    if (state.busy) return;
    if (!state.currentConversationId || state.currentConversationType !== "chat") {
        showToast("请打开一条已有的普通对话进行压缩。");
        return;
    }
    setBusy(true, "正在整理本地上下文…");
    try {
        const result = await apiRequest("/conversations/" + encodeURIComponent(state.currentConversationId)
            + "/compact", {method:"POST"});
        showToast(result.turns ? "已整理 " + result.turns + " 轮，历史约 " + result.before +
            " → " + result.after + " Token，下次发送生效。" : "历史较短或已整理，暂无可压缩内容。");
    } catch (error) { showToast(error.message); }
    finally { setBusy(false); }
}
el("compact").onclick = compactCurrent;

function handleSubmit(event) {
    event.preventDefault();
    const message = elements.input.value.trim();
    if (!message || state.busy) return;
    if (message === "/compact") {
        elements.input.value = "";
        return compactCurrent();
    }
    if (state.mode === "repair" && !elements.allowWrites.checked) {
        showToast("修复模式请先开启逐次审批文件修改");
        return;
    }
    elements.input.value = "";
    if (state.mode === "task") elements.conversation.replaceChildren();
    showPanel("conversation");
    addMessage("user", message);
    document.querySelector(".workspace").scrollTop = document.querySelector(".workspace").scrollHeight;
    execute(message, state.mode);
}

el("accept").onclick = () => decide(true);
el("reject").onclick = () => decide(false);
el("approval").oncancel = event => {event.preventDefault(); decide(false);};
el("stop").onclick = async () => {
    if (!jobId) return;
    try {
        await apiRequest("/jobs/" + jobId + "/stop", {method:"POST"});
        showToast("已请求停止，等待当前调用返回");
    } catch (error) { showToast(error.message); }
};
el("trace-toggle").onclick = () => {
    traceOpen = !traceOpen;
    el("usage-detail").hidden = !traceOpen;
    el("events").classList.toggle("hidden", !traceOpen);
    el("trace-toggle").setAttribute("aria-expanded", String(traceOpen));
    if (!el("events").children.length) {
        el("activity").classList.toggle("hidden", !traceOpen);
        el("progress").textContent = "发送请求后，这里会显示本次执行记录";
        el("stop").hidden = true;
    }
    el("events").scrollTop = el("events").scrollHeight;
};
el("search").oninput = () => {
    const term = el("search").value.trim().toLowerCase();
    elements.historyList.querySelectorAll(".history-item").forEach(row => {
        row.hidden = !row.textContent.toLowerCase().includes(term);
    });
};
el("menu").onclick = () => document.body.classList.toggle("drawer");
el("close-menu").onclick = () => document.body.classList.remove("drawer");
document.addEventListener("keydown", event => {
    if (event.key === "Escape") document.body.classList.remove("drawer");
});
el("stop-review").onclick = () => el("stop").click();
document.querySelectorAll("[data-mode]").forEach(btn => {
    btn.onclick = () => selectMode(btn.dataset.mode);
});
document.querySelectorAll("[data-example]").forEach(btn => {
    btn.onclick = () => {
        selectMode(btn.dataset.example);
        elements.input.value = btn.dataset.prompt;
    };
});
document.querySelector(".workspace").addEventListener("click", async event => {
    const button = event.target.closest(".copy");
    if (!button) return;
    try {
        await navigator.clipboard.writeText(button.parentElement.nextElementSibling.innerText);
        showToast("已复制回答");
    } catch { showToast("无法访问剪贴板，请手动复制"); }
});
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
    elements.allowWrites.checked = false;
    document.body.classList.remove("drawer");
    clearActivity();
    selectSkill("auto");
    setMode("chat");
    showPanel("welcome");

    renderHistoryList();

    elements.input.focus();
}

elements.form.addEventListener("submit", handleSubmit);

elements.input.addEventListener("keydown", (event) => {
    if (!event.isComposing && event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        elements.form.requestSubmit();
    }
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

    document.body.classList.remove("drawer");
    const openButton = event.target.closest("[data-open-id]");

    if (openButton) {
        openConversation(openButton.dataset.openId);
    }
});

async function initialize() {
    setMode("chat");

    await Promise.all([checkHealth(), loadSkills()]);

    const active = sessionStorage.getItem(runKey);
    if (active) await execute("", "chat", active);
    else await loadHistory({ restoreLast: true });
}

initialize();
function evaluationTable(id, headings, rows) {
    const table = document.createElement("table");
    const header = table.createTHead().insertRow();
    for (const name of headings) {
        const th = document.createElement("th");
        th.textContent = name;
        header.append(th);
    }
    const body = table.createTBody();
    for (const data of rows) {
        const row = body.insertRow();
        for (const value of data) row.insertCell().textContent = value ?? "—";
    }
    el(id).replaceChildren(table);
}

function showEvaluation(report) {
    if (!report) {
        el("eval-note").textContent = "还没有记录，可先运行一次离线预演。";
        el("eval-summary").replaceChildren();
        el("eval-details").replaceChildren();
        return;
    }
    const rows = report.summary;
    el("eval-note").textContent = (report.live ? "实测 · " + report.model : "离线 · 无模型评分")
        + " · 题库 " + (report.suite_id || "—") + " · 每组 " + rows[0].count + " 题次 · 窗口 " + report.budget.window
        + " · 预留 " + report.budget.reserve + " · 各列为组内合计，缺失数据显示为 —";
    evaluationTable("eval-summary",
        ["配置", "通过", "估算输入", "实际输入", "输出", "缓存命中率", "工具", "耗时(s)", "异常"],
        rows.map(r => [r.variant + " · " + r.title, r.passed == null ? null : r.passed + "/" + r.count,
            r.estimated, r.input, r.output, r.rate == null ? null : (100*r.rate).toFixed(1)+"%",
            r.tools, r.ms == null ? null : (r.ms/1000).toFixed(2), r.errors]));
    evaluationTable("eval-details",
        ["轮次", "题目", "组别", "技能", "结果", "估算输入", "调用", "工具", "压缩节省", "提示词版本"],
        report.rows.map(r => [r.cycle, r.case, r.variant, r.skill, r.outcome, r.estimated, r.calls, r.tools, r.saved, r.prompt_id]));
}

async function loadEvaluations(preview=false) {
    const select = el("eval-history");
    el("eval-run").disabled = select.disabled = true;
    el("eval-note").textContent = preview ? "正在预演…" : "读取报告…";
    try {
        if (preview) await apiRequest("/evaluations/preview", {method:"POST"});
        const {reports} = await apiRequest("/evaluations");
        select.replaceChildren(...reports.map((report,i) => new Option(
            (report.live ? "实测" : "预演") + " · " + new Date(report.time).toLocaleString(), i)));
        select.onchange = () => showEvaluation(reports[select.value]);
        showEvaluation(reports[0]);
    } catch (error) {
        el("eval-note").textContent = error.message;
    } finally {
        el("eval-run").disabled = select.disabled = false;
    }
}
el("eval-run").onclick = () => loadEvaluations(true);
el("eval-close").onclick = () => el("eval-panel").close();
el("eval-open").onclick = () => {
    document.body.classList.remove("drawer");
    el("eval-panel").showModal();
    loadEvaluations();
};
