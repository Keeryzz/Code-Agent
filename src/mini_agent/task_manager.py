
from copy import deepcopy
from typing import Any


class TaskManager:
    """
    任务状态管理器。

    负责记录一个任务及其所有步骤的执行状态。
    当前状态只保存在内存中，不进行持久化。
    """

    def __init__(self):
        self._task_state: dict[str, Any] | None = None

    def create_task(self, plan: dict) -> dict:
        """
        根据 Planner 生成的计划创建任务状态。

        所有步骤初始状态均为 pending。
        """

        if not isinstance(plan, dict):
            raise TypeError("plan 必须是字典")

        goal = plan.get("goal")
        steps = plan.get("steps")

        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("任务目标不能为空")

        if not isinstance(steps, list) or not steps:
            raise ValueError("任务必须包含至少一个步骤")

        tracked_steps = []

        for index, step in enumerate(steps, start=1):

            if not isinstance(step, dict):
                raise ValueError(f"第 {index} 个步骤格式不正确")

            description = step.get("description")
            expected_result = step.get("expected_result")

            if not isinstance(description, str) or not description.strip():
                raise ValueError(f"第 {index} 个步骤缺少 description")

            if (
                not isinstance(expected_result, str)
                or not expected_result.strip()
            ):
                raise ValueError(
                    f"第 {index} 个步骤缺少 expected_result"
                )

            tracked_steps.append({
                "number": index,
                "description": description.strip(),
                "expected_result": expected_result.strip(),
                "status": "pending",
                "result": None,
                "error": None,
            })

        self._task_state = {
            "goal": goal.strip(),
            "status": "planned",
            "total_steps": len(tracked_steps),
            "completed_steps": 0,
            "failed_steps": 0,
            "current_step": None,
            "steps": tracked_steps,
        }

        return self.get_state()

    def _get_step(self, step_number: int) -> dict:
        """
        根据步骤编号获取步骤。

        步骤编号从 1 开始。
        """

        if self._task_state is None:
            raise RuntimeError("当前没有已创建的任务")

        if (
            isinstance(step_number, bool)
            or not isinstance(step_number, int)
        ):
            raise TypeError("step_number 必须是整数")

        if not 1 <= step_number <= self._task_state["total_steps"]:
            raise ValueError("步骤编号超出范围")

        return self._task_state["steps"][step_number - 1]

    def start_step(self, step_number: int) -> dict:
        """
        将指定步骤标记为正在执行。
        """

        if self._task_state is None:
            raise RuntimeError("请先创建任务")

        if self._task_state["status"] in {"completed", "failed"}:
            raise RuntimeError("当前任务已经结束")

        if self._task_state["current_step"] is not None:
            raise RuntimeError("当前仍有步骤正在执行")

        step = self._get_step(step_number)

        if step["status"] != "pending":
            raise RuntimeError("只有待执行步骤才能启动")

        step["status"] = "running"

        self._task_state["current_step"] = step_number
        self._task_state["status"] = "running"

        return self.get_state()

    def complete_step(
        self,
        step_number: int,
        result: str,
    ) -> dict:
        """
        将正在执行的步骤标记为完成。
        """

        step = self._get_step(step_number)

        if (
            self._task_state["current_step"] != step_number
            or step["status"] != "running"
        ):
            raise RuntimeError("该步骤当前并未处于执行状态")

        step["status"] = "completed"
        step["result"] = str(result)

        self._task_state["current_step"] = None

        completed_count = sum(
            item["status"] == "completed"
            for item in self._task_state["steps"]
        )

        self._task_state["completed_steps"] = completed_count

        if completed_count == self._task_state["total_steps"]:
            self._task_state["status"] = "completed"
        else:
            self._task_state["status"] = "running"

        return self.get_state()

    def fail_step(
        self,
        step_number: int,
        error: str,
    ) -> dict:
        """
        将正在执行的步骤标记为失败。
        """

        step = self._get_step(step_number)

        if (
            self._task_state["current_step"] != step_number
            or step["status"] != "running"
        ):
            raise RuntimeError("该步骤当前并未处于执行状态")

        step["status"] = "failed"
        step["error"] = str(error)

        self._task_state["current_step"] = None
        self._task_state["failed_steps"] += 1
        self._task_state["status"] = "failed"

        return self.get_state()

    def get_state(self) -> dict | None:
        """
        返回当前任务状态的独立副本。

        使用 deepcopy 防止外部代码直接修改内部状态。
        """

        if self._task_state is None:
            return None

        return deepcopy(self._task_state)
