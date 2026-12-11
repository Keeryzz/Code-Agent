
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASKS_DIR = PROJECT_ROOT / "data" / "tasks"
TASK_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")


class TaskStorage:
    """负责将任务状态以 JSON 文件形式持久化到本地。"""

    def __init__(self, storage_dir: str | Path | None = None):
        self.storage_dir = (
            Path(storage_dir).expanduser().resolve()
            if storage_dir is not None
            else DEFAULT_TASKS_DIR
        )

    @staticmethod
    def _validate_task_id(task_id: str) -> str:
        if (
            not isinstance(task_id, str)
            or not TASK_ID_PATTERN.fullmatch(task_id)
        ):
            raise ValueError("task_id 格式无效")

        return task_id

    def _task_path(self, task_id: str) -> Path:
        safe_task_id = self._validate_task_id(task_id)
        return self.storage_dir / f"{safe_task_id}.json"

    def save(self, task_state: dict[str, Any]) -> None:
        """原子写入任务 JSON，避免进程中断时留下半份任务文件。"""

        if not isinstance(task_state, dict):
            raise TypeError("task_state 必须是字典")

        task_id = self._validate_task_id(
            task_state.get("task_id")
        )

        target = self._task_path(task_id)

        self.storage_dir.mkdir(parents=True, exist_ok=True)

        temporary = self.storage_dir / (
            f".{task_id}.{uuid.uuid4().hex}.tmp"
        )

        content = json.dumps(
            task_state,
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

    def load(self, task_id: str) -> dict[str, Any]:
        """读取指定任务；不存在或 JSON 损坏时明确报错。"""

        target = self._task_path(task_id)

        if not target.is_file():
            raise FileNotFoundError(
                f"任务不存在：{task_id}"
            )

        try:
            data = json.loads(
                target.read_text(encoding="utf-8")
            )

        except json.JSONDecodeError as exc:
            raise ValueError(
                f"任务文件 JSON 格式损坏：{task_id}"
            ) from exc

        if (
            not isinstance(data, dict)
            or data.get("task_id") != task_id
        ):
            raise ValueError(
                f"任务文件内容无效：{task_id}"
            )

        return data

    def list_tasks(self) -> list[dict[str, Any]]:
        """读取所有有效任务，并按最近更新时间倒序排列。"""

        if not self.storage_dir.is_dir():
            return []

        tasks = []

        for task_file in self.storage_dir.glob("*.json"):

            task_id = task_file.stem

            try:
                task = self.load(task_id)

            except (ValueError, OSError):
                continue

            tasks.append(task)

        return sorted(
            tasks,
            key=lambda item: item.get("updated_at", ""),
            reverse=True,
        )

    def delete(self, task_id: str) -> None:
        """删除指定任务记录，不会删除 Agent 修改过的项目文件。"""

        target = self._task_path(task_id)

        if not target.is_file():
            raise FileNotFoundError(
                f"任务不存在：{task_id}"
            )

        target.unlink()
