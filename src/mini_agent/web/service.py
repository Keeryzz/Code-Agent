
"""Web 层与现有 Code Agent 的业务衔接。"""

from threading import RLock
from typing import Any

from mini_agent.config import AppConfig, load_config, require_api_key
from mini_agent.task_storage import TaskStorage


class AgentService:
    """管理 Web 服务使用的 Agent 实例和任务访问。"""

    def __init__(
        self,
        config: AppConfig | None = None,
        agent: Any | None = None,
    ):
        self.config = config
        self._agent = agent
        self._storage: TaskStorage | None = None
        self._lock = RLock()

    def _ensure_runtime(self) -> None:
        """延迟初始化配置、任务存储和 Agent。"""

        if self.config is None:
            self.config = load_config()

        if self._storage is None:
            self._storage = TaskStorage(self.config.tasks_dir)

        if self._agent is None:
            from mini_agent.agent import Agent

            self._agent = Agent(task_storage=self._storage)

    def _require_model_access(self) -> None:
        """先加载 .env，再检查 API Key。"""

        self._ensure_runtime()
        require_api_key()

    def chat(
        self,
        message: str,
        allow_file_writes: bool = False,
    ) -> str:
        with self._lock:
            self._require_model_access()

            return self._agent.chat(
                message,
                allow_file_writes=allow_file_writes,
            )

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

            return {
                "task_id": state["task_id"],
                "status": state["status"],
                "report": report,
                "task": state,
            }

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            self._ensure_runtime()
            return self._agent.list_tasks()

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_runtime()

            if self._storage is None:
                raise RuntimeError("任务存储尚未初始化")

            return self._storage.load(task_id)
