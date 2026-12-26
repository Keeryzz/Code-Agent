
"""普通对话会话的本地 JSON 持久化。"""

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CONVERSATION_ID_PATTERN = re.compile(r"^chat-[a-f0-9]{32}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def generate_title(text: str, max_length: int = 36) -> str:
    """从首条用户输入生成无需调用模型的简洁标题。"""

    if not isinstance(text, str):
        raise TypeError("标题来源必须是字符串")

    if (
        isinstance(max_length, bool)
        or not isinstance(max_length, int)
        or max_length < 8
    ):
        raise ValueError("max_length 必须是大于等于 8 的整数")

    title = " ".join(text.strip().split())
    title = title.lstrip("，。！？；：、 ")

    prefixes = (
        "可以帮我",
        "请你帮我",
        "麻烦帮我",
        "请帮我",
        "帮我",
        "麻烦你",
        "请问",
        "我想知道",
        "我想了解",
        "能不能",
        "请解释",
        "解释一下",
    )

    for prefix in prefixes:
        if title.startswith(prefix):
            title = title[len(prefix):].lstrip("，。！？；：、 ")
            break

    if not title:
        title = "新建对话"

    if len(title) > max_length:
        title = title[:max_length - 1].rstrip() + "…"

    return title


class ConversationStorage:
    """保存普通对话；每个会话使用独立 JSON 文件。"""

    def __init__(self, storage_dir: str | Path):
        self.storage_dir = Path(storage_dir).expanduser().resolve()

    @staticmethod
    def _validate_id(conversation_id: str) -> str:
        if (
            not isinstance(conversation_id, str)
            or not CONVERSATION_ID_PATTERN.fullmatch(conversation_id)
        ):
            raise ValueError("conversation_id 格式无效")

        return conversation_id

    def _path(self, conversation_id: str) -> Path:
        safe_id = self._validate_id(conversation_id)
        return self.storage_dir / f"{safe_id}.json"

    def create(self, first_message: str) -> dict[str, Any]:
        if not isinstance(first_message, str) or not first_message.strip():
            raise ValueError("首条对话内容不能为空")

        now = _now()

        record = {
            "conversation_id": f"chat-{uuid.uuid4().hex}",
            "type": "chat",
            "title": generate_title(first_message),
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }

        self.save(record)
        return record

    def save(self, record: dict[str, Any]) -> None:
        if not isinstance(record, dict):
            raise TypeError("conversation 必须是字典")

        conversation_id = self._validate_id(
            record.get("conversation_id")
        )

        target = self._path(conversation_id)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

        temporary = self.storage_dir / (
            f".{conversation_id}.{uuid.uuid4().hex}.tmp"
        )

        content = json.dumps(
            record,
            ensure_ascii=False,
            indent=2,
        )

        try:
            with temporary.open("w", encoding="utf-8") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())

            os.replace(temporary, target)

        finally:
            if temporary.exists():
                temporary.unlink()

    def load(self, conversation_id: str) -> dict[str, Any]:
        target = self._path(conversation_id)

        if not target.is_file():
            raise FileNotFoundError(
                f"对话不存在：{conversation_id}"
            )

        try:
            record = json.loads(
                target.read_text(encoding="utf-8")
            )

        except json.JSONDecodeError as exc:
            raise ValueError(
                f"对话文件 JSON 格式损坏：{conversation_id}"
            ) from exc

        if (
            not isinstance(record, dict)
            or record.get("conversation_id") != conversation_id
            or not isinstance(record.get("messages"), list)
        ):
            raise ValueError(
                f"对话文件内容无效：{conversation_id}"
            )

        return record

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *, groups: list | None = None,
    ) -> dict[str, Any]:

        if role not in {"user", "assistant"}:
            raise ValueError(
                "只允许保存 user 或 assistant 消息"
            )

        if not isinstance(content, str):
            raise TypeError("消息内容必须是字符串")

        record = self.load(conversation_id)

        record["messages"].append({
            "role": role,
            "content": content,
            "timestamp": _now(),
        })

        if groups and role == "assistant":
            history = record.setdefault("tool_history", {})
            if isinstance(history, dict):
                history[str(len(record["messages"]) - 1)] = groups
                record["tool_history"] = dict(list(history.items())[-15:])
        record["updated_at"] = _now()

        self.save(record)

        return record

    def list_conversations(self) -> list[dict[str, Any]]:
        if not self.storage_dir.is_dir():
            return []

        records = []

        for path in self.storage_dir.glob("chat-*.json"):

            conversation_id = path.stem

            try:
                record = self.load(conversation_id)

            except (ValueError, OSError):
                continue

            records.append({
                "id": record["conversation_id"],
                "type": "chat",
                "title": record.get("title", "未命名对话"),
                "status": "active",
                "created_at": record.get("created_at"),
                "updated_at": record.get("updated_at"),
            })

        return sorted(
            records,
            key=lambda item: item.get("updated_at") or "",
            reverse=True,
        )

    def delete(self, conversation_id: str) -> None:
        target = self._path(conversation_id)

        if not target.is_file():
            raise FileNotFoundError(
                f"对话不存在：{conversation_id}"
            )

        target.unlink()
