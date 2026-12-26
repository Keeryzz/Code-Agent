"""Web 层与现有 Code Agent 的业务衔接。"""

from datetime import datetime, timezone
from threading import RLock
from typing import Any

from collections import OrderedDict
from mini_agent.runtime import current
from mini_agent.context_manager import compact_history, estimate
from mini_agent.web.tool_history import remember, restore
from mini_agent.config import AppConfig, load_config, require_api_key
from mini_agent.conversation_storage import ConversationStorage, generate_title
from mini_agent.task_storage import TaskStorage


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AgentService:
    """管理 Agent、普通对话会话以及 Coding Task 历史。"""

    def __init__(self, config: AppConfig | None = None, agent: Any | None = None):
        self.config = config
        self._agent = agent
        self._storage: TaskStorage | None = None
        self._conversation_storage: ConversationStorage | None = None
        self._lock = RLock()
        self._prefixes = OrderedDict()

    def _ensure_runtime(self) -> None:
        """延迟初始化配置、两类存储和 Agent。"""
        if self.config is None:
            self.config = load_config()
        if self._storage is None:
            self._storage = TaskStorage(self.config.tasks_dir)
        if self._conversation_storage is None:
            self._conversation_storage = ConversationStorage(
                self.config.tasks_dir / "conversations"
            )
        if self._agent is None:
            from mini_agent.agent import Agent
            self._agent = Agent(task_storage=self._storage)

    def _require_model_access(self) -> None:
        self._ensure_runtime()
        require_api_key()

    def _require_storage(self) -> tuple[TaskStorage, ConversationStorage]:
        self._ensure_runtime()
        if self._storage is None or self._conversation_storage is None:
            raise RuntimeError("历史记录存储尚未初始化")
        return self._storage, self._conversation_storage

    def chat(self, message: str, allow_file_writes: bool = False) -> str:
        """保留原有无会话接口，供 CLI 或旧调用方使用。"""
        with self._lock:
            self._require_model_access()
            return self._agent.chat(message, allow_file_writes=allow_file_writes)

    def compact_conversation(self, conversation_id):
        with self._lock:
            _, storage = self._require_storage()
            record = storage.load(conversation_id)
            messages = restore(record, len(record["messages"]) + 1)
            reduced, count = compact_history(messages)
            if count and count > record.get("compact_count", 0):
                record["compact_count"] = count
                storage.save(record)
            else:
                count = 0
            return dict(turns=count, before=estimate(messages), after=estimate(reduced))

    def chat_conversation(
        self,
        message: str,
        conversation_id: str | None = None,
        allow_file_writes: bool = False,
        *, repair: bool = False,
    ) -> dict[str, Any]:
        """执行一次有持久化、上下文隔离的普通对话。"""
        with self._lock:
            self._require_model_access()
            _, conversation_storage = self._require_storage()

            if conversation_id is None:
                record = conversation_storage.create(message)
                conversation_id = record["conversation_id"]
            else:
                record = conversation_storage.load(conversation_id)

            # 只跨轮复用同一会话的摘要，统计总数仍以本次运行为界。
            run = current.get()
            if run:
                run.meter.previous = self._prefixes.get(conversation_id)

            previous_messages = restore(record, len(record["messages"]) + 1)
            prior_count = getattr(self._agent, "compact_count", 0)
            if hasattr(self._agent, "compact_count"):
                self._agent.web_history = True
                self._agent.compact_count = record.get("compact_count", 0)
            conversation_storage.append_message(
                conversation_id, "user", message
            )

            # Agent 本身维护 messages。Web 层在每次请求前注入当前会话上下文，
            # 请求结束后清空到 system prompt，防止两个会话互相污染。
            agent_messages = getattr(self._agent, "messages", None)
            can_isolate = isinstance(agent_messages, list)
            system_message = (
                dict(agent_messages[0])
                if can_isolate and agent_messages
                and agent_messages[0].get("role") == "system"
                else None
            )
            if can_isolate:
                self._agent.messages = (
                    ([system_message] if system_message else [])
                    + previous_messages
                )

            try:
                handler = self._agent.repair_code if repair else self._agent.chat
                response = handler(
                    message,
                    allow_file_writes=allow_file_writes,
                )
            except Exception:
                # 用户消息已保存，失败时不伪造 assistant 回复。
                raise
            else:
                groups = remember(self._agent.messages) if can_isolate and not repair else []
                conversation_storage.append_message(
                    conversation_id, "assistant", response, groups=groups
                )
            finally:
                compact_count = getattr(self._agent, "compact_count", 0)
                if hasattr(self._agent, "compact_count"):
                    self._agent.web_history = False
                    self._agent.compact_count = prior_count
                if can_isolate:
                    self._agent.messages = [system_message] if system_message else []

            saved = conversation_storage.load(conversation_id)
            if compact_count and not repair:
                saved["compact_count"] = compact_count
            if run := current.get():
                self._prefixes[conversation_id] = run.meter.previous
                self._prefixes.move_to_end(conversation_id)
                if len(self._prefixes) > 64:
                    self._prefixes.popitem(last=False)
                saved["trace_id"] = run.id
            if run or compact_count:
                conversation_storage.save(saved)
            return {
                "conversation_id": conversation_id,
                "title": saved.get("title", "未命名对话"),
                "response": response,
            }

    def _save_task_exchange(
        self,
        state: dict[str, Any],
        user_message: str,
        report: str,
        *,
        initial: bool,
    ) -> dict[str, Any]:
        """把任务请求和可见报告写入任务历史，不保存隐藏推理。"""
        task_storage, _ = self._require_storage()
        now = _now()
        state["type"] = "task"
        state.setdefault(
            "title",
            generate_title(user_message or state.get("goal", "Coding Task")),
        )
        messages = list(state.get("messages", []))
        if initial and not messages:
            messages.append({
                "role": "user",
                "content": user_message,
                "timestamp": state.get("created_at", now),
            })
        elif not initial:
            messages.append({
                "role": "user",
                "content": user_message,
                "timestamp": now,
            })
        messages.append({
            "role": "assistant",
            "content": report,
            "timestamp": now,
        })
        state["messages"] = messages
        state["report"] = report
        if run := current.get():
            state["trace_id"] = run.id
        state["updated_at"] = now
        task_storage.save(state)
        return state

    def run_task(
        self,
        task: str,
        allow_file_writes: bool = False,
        max_replans: int = 2,
    ) -> dict[str, Any]:
        with self._lock:
            self._require_model_access()
            report = self._agent.plan_and_execute(
                task,
                allow_file_writes=allow_file_writes,
                max_replans=max_replans,
            )
            state = self._agent.get_task_state()
            if not isinstance(state, dict):
                raise RuntimeError("Agent 没有返回有效的任务状态")
            state = self._save_task_exchange(state, task, report, initial=True)
            return {
                "task_id": state["task_id"],
                "status": state["status"],
                "report": report,
                "task": state,
            }

    def resume_task(
        self,
        task_id: str,
        allow_file_writes: bool = False,
        max_replans: int = 2,
    ) -> dict[str, Any]:
        with self._lock:
            self._require_model_access()
            report = self._agent.resume_task(
                task_id,
                allow_file_writes=allow_file_writes,
                max_replans=max_replans,
            )
            state = self._agent.get_task_state()
            if not isinstance(state, dict):
                raise RuntimeError("Agent 没有返回有效的任务状态")
            state = self._save_task_exchange(
                state, "继续执行这个任务。", report, initial=False
            )
            return {
                "task_id": state["task_id"],
                "status": state["status"],
                "report": report,
                "task": state,
            }

    def list_tasks(self) -> list[dict[str, Any]]:
        """兼容旧任务列表接口。"""
        with self._lock:
            self._ensure_runtime()
            return self._agent.list_tasks()

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task_storage, _ = self._require_storage()
            return task_storage.load(task_id)

    def list_conversations(self) -> list[dict[str, Any]]:
        """返回普通对话和 Coding Task 的统一历史摘要。"""
        with self._lock:
            task_storage, conversation_storage = self._require_storage()
            items = conversation_storage.list_conversations()
            for task in task_storage.list_tasks():
                user_request = task.get("user_request") or task.get("goal") or "Coding Task"
                items.append({
                    "id": task["task_id"],
                    "type": "task",
                    "title": task.get("title") or generate_title(user_request),
                    "status": task.get("status", "unknown"),
                    "created_at": task.get("created_at"),
                    "updated_at": task.get("updated_at"),
                    "completed_steps": task.get("completed_steps", 0),
                    "total_steps": task.get("total_steps", len(task.get("steps", []))),
                })
            return sorted(
                items,
                key=lambda item: item.get("updated_at") or "",
                reverse=True,
            )

    def get_conversation(self, conversation_id: str) -> dict[str, Any]:
        """读取普通对话或任务详情，并兼容旧任务记录。"""
        with self._lock:
            task_storage, conversation_storage = self._require_storage()
            if conversation_id.startswith("chat-"):
                record = conversation_storage.load(conversation_id)
                record.pop("tool_history", None)
                return record

            task = task_storage.load(conversation_id)
            user_request = task.get("user_request") or task.get("goal") or "Coding Task"
            task.setdefault("type", "task")
            task.setdefault("title", generate_title(user_request))
            if not isinstance(task.get("messages"), list):
                task["messages"] = []
            if not task["messages"]:
                task["messages"].append({
                    "role": "user",
                    "content": user_request,
                    "timestamp": task.get("created_at"),
                })
                if task.get("report"):
                    task["messages"].append({
                        "role": "assistant",
                        "content": task["report"],
                        "timestamp": task.get("updated_at"),
                    })
            return task

    def delete_conversation(self, conversation_id: str) -> None:
        """删除历史 JSON，不触碰 Agent 已修改的项目文件。"""
        with self._lock:
            task_storage, conversation_storage = self._require_storage()
            if conversation_id.startswith("chat-"):
                conversation_storage.delete(conversation_id)
                self._prefixes.pop(conversation_id, None)
            else:
                task_storage.delete(conversation_id)