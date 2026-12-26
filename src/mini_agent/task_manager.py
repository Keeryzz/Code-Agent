
from copy import deepcopy
from datetime import datetime, timezone
import uuid
from typing import Any

from mini_agent.task_storage import TaskStorage


MAX_TASK_STEPS = 8

VALID_TASK_STATUSES = {
    "planned",
    "running",
    "completed",
    "failed",
    "interrupted",
}

VALID_STEP_STATUSES = {
    "pending",
    "running",
    "completed",
    "failed",
    "interrupted",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TaskManager:
    """管理任务状态，并在每次状态变化后保存到本地。"""

    def __init__(self, storage: TaskStorage | None = None):
        self.storage = storage or TaskStorage()
        self._task_state: dict[str, Any] | None = None

    def _require_task(self) -> dict[str, Any]:
        if self._task_state is None:
            raise RuntimeError("当前没有已加载或创建的任务")

        return self._task_state

    def _save(self) -> None:
        state = self._require_task()
        state["updated_at"] = _now()
        self.storage.save(state)

    @staticmethod
    def _validate_plan(plan: dict) -> tuple[str, list[dict]]:
        if not isinstance(plan, dict):
            raise TypeError("plan 必须是字典")

        goal = plan.get("goal")
        steps = plan.get("steps")

        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("任务目标不能为空")

        if not isinstance(steps, list) or not steps:
            raise ValueError("任务必须包含至少一个步骤")

        if len(steps) > MAX_TASK_STEPS:
            raise ValueError(
                f"任务最多允许 {MAX_TASK_STEPS} 个步骤"
            )

        normalized_steps = []

        for index, step in enumerate(steps, start=1):

            if not isinstance(step, dict):
                raise ValueError(
                    f"第 {index} 个步骤格式不正确"
                )

            description = step.get("description")
            expected_result = step.get("expected_result")

            if not isinstance(description, str) or not description.strip():
                raise ValueError(
                    f"第 {index} 个步骤缺少 description"
                )

            if (
                not isinstance(expected_result, str)
                or not expected_result.strip()
            ):
                raise ValueError(
                    f"第 {index} 个步骤缺少 expected_result"
                )

            normalized_steps.append({
                "step_id": uuid.uuid4().hex,
                "number": index,
                "description": description.strip(),
                "expected_result": expected_result.strip(),
                "status": "pending",
                "result": None,
                "error": None,
                "resume_check_required": False,
            })

        return goal.strip(), normalized_steps

    def create_task(
        self,
        plan: dict,
        user_request: str = "",
        skill: str | None = None,
    ) -> dict:
        """创建任务、初始化所有步骤，并立即持久化。"""

        if not isinstance(user_request, str):
            raise TypeError("user_request 必须是字符串")

        goal, steps = self._validate_plan(plan)
        now = _now()

        self._task_state = {
            "task_id": uuid.uuid4().hex,
            "goal": goal,
            "user_request": user_request.strip(),
            "skill": skill,
            "status": "planned",
            "plan_version": 1,
            "total_steps": len(steps),
            "completed_steps": 0,
            "failed_steps": 0,
            "current_step": None,
            "steps": steps,
            "replan_history": [],
            "recovery_history": [],
            "created_at": now,
            "updated_at": now,
        }

        self._save()

        return self.get_state()

    def _get_step(self, step_number: int) -> dict:
        state = self._require_task()

        if (
            isinstance(step_number, bool)
            or not isinstance(step_number, int)
        ):
            raise TypeError("step_number 必须是整数")

        if not 1 <= step_number <= state["total_steps"]:
            raise ValueError("步骤编号超出范围")

        step = state["steps"][step_number - 1]

        if step["number"] != step_number:
            raise RuntimeError(
                "任务步骤编号不连续，状态数据可能已损坏"
            )

        return step

    def start_step(self, step_number: int) -> dict:
        """开始步骤；要求前面的步骤都已完成。"""

        state = self._require_task()

        if state["status"] not in {"planned", "running"}:
            raise RuntimeError(
                f"当前任务状态为 {state['status']}，不能启动新步骤"
            )

        if state["current_step"] is not None:
            raise RuntimeError("当前仍有步骤正在执行")

        step = self._get_step(step_number)

        if step["status"] != "pending":
            raise RuntimeError("只有待执行步骤才能启动")

        previous_steps = state["steps"][:step_number - 1]

        if any(
            item["status"] != "completed"
            for item in previous_steps
        ):
            raise RuntimeError(
                "必须先完成前面的步骤，才能启动当前步骤"
            )

        step.pop("verification", None)
        step["status"] = "running"

        step["resume_check_required"] = bool(
            step.get("resume_check_required", False)
        )

        state["current_step"] = step_number
        state["status"] = "running"

        self._save()

        return self.get_state()

    def record_verification(self, number, verdict, note):
        self._get_step(number)["verification"] = {"status": verdict, "note": note}

    def complete_step(
        self,
        step_number: int,
        result: str,
    ) -> dict:
        """记录步骤结果，并更新整个任务的完成状态。"""

        state = self._require_task()
        step = self._get_step(step_number)

        if (
            state["current_step"] != step_number
            or step["status"] != "running"
        ):
            raise RuntimeError(
                "该步骤当前并未处于执行状态"
            )

        step["status"] = "completed"
        step["result"] = str(result)
        step["error"] = None
        step["resume_check_required"] = False

        state["current_step"] = None

        state["completed_steps"] = sum(
            item["status"] == "completed"
            for item in state["steps"]
        )

        if state["completed_steps"] == state["total_steps"]:
            state["status"] = "completed"
        else:
            state["status"] = "running"

        self._save()

        return self.get_state()

    def fail_step(
        self,
        step_number: int,
        error: str,
    ) -> dict:
        """记录失败步骤和错误，并将任务标记为 failed。"""

        state = self._require_task()
        step = self._get_step(step_number)

        if (
            state["current_step"] != step_number
            or step["status"] != "running"
        ):
            raise RuntimeError(
                "该步骤当前并未处于执行状态"
            )

        step["status"] = "failed"
        step["error"] = str(error)

        state["current_step"] = None
        state["failed_steps"] += 1
        state["status"] = "failed"

        self._save()

        return self.get_state()

    def load_task(self, task_id: str) -> dict:
        """
        从磁盘加载任务。

        如果发现任务或步骤之前处于 running，
        就将其标记为 interrupted。
        """

        state = self.storage.load(task_id)

        if state.get("status") not in VALID_TASK_STATUSES:
            raise ValueError("任务状态无效")

        steps = state.get("steps")

        if not isinstance(steps, list):
            raise ValueError("任务步骤数据无效")

        running_steps = [
            step for step in steps
            if (
                isinstance(step, dict)
                and step.get("status") == "running"
            )
        ]

        if running_steps or state.get("status") == "running":

            interrupted_numbers = []

            for step in running_steps:
                step["status"] = "interrupted"
                step["resume_check_required"] = True

                interrupted_numbers.append(
                    step.get("number")
                )

            state["current_step"] = None
            state["status"] = "interrupted"

            state.setdefault("recovery_history", []).append({
                "event": "process_interruption_detected",
                "interrupted_steps": interrupted_numbers,
                "recorded_at": _now(),
            })

            self._task_state = state
            self._save()

        else:
            self._task_state = state

        return self.get_state()

    def prepare_resume(self) -> dict:
        """
        准备恢复任务。

        将 failed 或 interrupted 步骤转回 pending，
        同时要求恢复后的 Agent 先检查实际状态。
        """

        state = self._require_task()

        if state["status"] == "completed":
            raise RuntimeError("任务已经完成，无需恢复")

        if (
            state["status"] == "running"
            or state["current_step"] is not None
        ):
            raise RuntimeError(
                "任务仍处于执行状态，不能直接恢复"
            )

        reset_numbers = []

        for step in state["steps"]:

            if step["status"] in {"failed", "interrupted"}:

                step["previous_error"] = step.get("error")
                step["status"] = "pending"
                step["error"] = None
                step["resume_check_required"] = True

                reset_numbers.append(step["number"])

        if not any(
            step["status"] == "pending"
            for step in state["steps"]
        ):
            raise RuntimeError(
                "任务没有可恢复的待执行步骤"
            )

        state["current_step"] = None
        state["status"] = "planned"

        state.setdefault("recovery_history", []).append({
            "event": "resume_prepared",
            "reset_steps": reset_numbers,
            "recorded_at": _now(),
        })

        self._save()

        return self.get_state()

    def apply_replan(
        self,
        new_plan: dict,
        reason: str,
    ) -> dict:
        """
        保留已完成步骤，用新计划替换失败及未执行步骤。
        """

        state = self._require_task()

        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("重新规划原因不能为空")

        if state["current_step"] is not None:
            raise RuntimeError(
                "必须先结束当前步骤，才能重新规划"
            )

        goal, new_steps = self._validate_plan(new_plan)

        completed = [
            deepcopy(step)
            for step in state["steps"]
            if step["status"] == "completed"
        ]

        remaining = [
            deepcopy(step)
            for step in state["steps"]
            if step["status"] != "completed"
        ]

        previous_version = state["plan_version"]

        state.setdefault("replan_history", []).append({
            "from_version": previous_version,
            "reason": reason.strip(),
            "replaced_steps": remaining,
            "new_goal": goal,
            "new_steps": deepcopy(new_steps),
            "recorded_at": _now(),
        })

        # 保留完成步骤；新步骤从已完成步骤之后开始编号。
        for offset, step in enumerate(
            new_steps,
            start=len(completed) + 1,
        ):
            step["number"] = offset

        # 新计划的第一步先核验现场，防止重复执行失败步骤
        # 中可能已经产生副作用的操作。
        new_steps[0]["resume_check_required"] = True
        new_steps[0]["previous_error"] = reason.strip()

        state["steps"] = completed + new_steps
        state["goal"] = goal
        state["plan_version"] = previous_version + 1
        state["total_steps"] = len(state["steps"])
        state["completed_steps"] = len(completed)
        state["current_step"] = None
        state["status"] = "planned"

        self._save()

        return self.get_state()

    def record_replan_failure(self, error: str) -> dict:
        """持久化动态重新规划本身失败的原因。"""

        state = self._require_task()

        state.setdefault("replan_history", []).append({
            "from_version": state["plan_version"],
            "replan_failed": True,
            "error": str(error),
            "recorded_at": _now(),
        })

        self._save()

        return self.get_state()

    def get_state(self) -> dict | None:
        """返回内部状态的深拷贝，避免外部直接修改内部数据。"""

        if self._task_state is None:
            return None

        return deepcopy(self._task_state)

    def list_tasks(self) -> list[dict]:
        """列出持久化任务的摘要信息。"""

        tasks = self.storage.list_tasks()

        return [
            {
                "task_id": item.get("task_id"),
                "goal": item.get("goal"),
                "status": item.get("status"),
                "completed_steps": item.get("completed_steps", 0),
                "total_steps": item.get("total_steps", 0),
                "plan_version": item.get("plan_version", 1),
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
            }
            for item in tasks
        ]
