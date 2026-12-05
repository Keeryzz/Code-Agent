
from mini_agent.llm import call_llm
from mini_agent.tool_registry import ToolRegistry
from mini_agent.planner import Planner
from mini_agent.task_manager import TaskManager
from mini_agent.task_storage import TaskStorage


SYSTEM_PROMPT = """
你是一个专业、严谨的 Code Agent。

你拥有以下工具：

1. list_files：查看项目目录。
2. read_file：读取项目文件。
3. write_file：创建或修改项目文件。
4. search_files：搜索项目内容。
5. run_command：执行允许的开发检查命令。
6. get_file_diff：查看文件最近一次修改前后的差异。
7. restore_file：将文件恢复到最近一次修改之前的状态。

你的代码分析与修复工作流程：

第一步：了解代码。
需要分析某个文件时，优先使用 read_file，
必要时使用 list_files 和 search_files。

第二步：检查问题。
根据用户要求使用 run_command 运行允许的语法检查或测试命令。

第三步：分析错误。
根据真实执行结果和代码内容定位原因，不要凭空猜测。

第四步：修改代码。
只有当前请求明确获得文件写入授权时，才能使用 write_file。

第五步：检查修改。
修改后使用 get_file_diff 检查实际差异。

第六步：验证修改。
根据真实工具输出判断检查是否通过。

工作原则：

- 不要假装执行了没有执行的操作。
- 不要把推测描述成已经验证的事实。
- 修改代码之前，先了解原有代码。
- 尽量保留原有结构，避免无关重构。
- 只修改与当前任务直接相关的文件。
- 不要访问密钥、环境变量或其他敏感文件。
- 只有用户明确要求恢复时，才能使用 restore_file。
- 必须根据工具实际返回的结果回答用户。
""".strip()


# =========================
# Agent 基础配置
# =========================

MAX_HISTORY_TURNS = 15
MAX_AGENT_STEPS = 20

# 自主修复最多追加 3 次
MAX_REPAIR_ATTEMPTS = 3
MAX_REPAIR_OUTPUT_CHARS = 12000

# 一个任务最多自动重新规划 2 次
MAX_TASK_REPLANS = 2

REPAIR_CHECK_COMMANDS = (
    "python -m compileall -q src",
    "python -m unittest discover",
)


class Agent:

    def __init__(
        self,
        task_storage: TaskStorage | None = None,
    ):

        # 1. 初始化对话历史
        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

        # 2. 初始化工具注册表
        self.tool_registry = ToolRegistry()

        # 3. 初始化 Planner
        self.planner = Planner()

        # 4. 初始化 TaskManager 和 TaskStorage
        self.task_manager = TaskManager(
            storage=task_storage
        )

    # =========================
    # 上下文管理
    # =========================

    def _get_recent_turn_messages(self) -> list[dict]:
        """按完整用户对话轮次保留最近的上下文。"""

        turns = []
        current_turn = []

        for message in self.messages[1:]:

            if message.get("role") == "user":

                if current_turn:
                    turns.append(current_turn)

                current_turn = [message]

            elif current_turn:
                current_turn.append(message)

        if current_turn:
            turns.append(current_turn)

        recent_turns = turns[-MAX_HISTORY_TURNS:]

        return [
            message
            for turn in recent_turns
            for message in turn
        ]

    def _build_context_messages(
        self,
        allow_file_writes: bool = False,
    ) -> list[dict]:
        """构造当前请求的系统消息、权限说明和近期对话。"""

        system_message = dict(self.messages[0])

        recent_messages = self._get_recent_turn_messages()

        if allow_file_writes:

            permission_note = """
当前请求已经获得用户的文件写入授权。
可以根据用户明确提出的任务使用 write_file。
只修改与当前任务直接相关的文件。
"""

        else:

            permission_note = """
当前请求没有获得文件写入授权。
可以读取、分析、搜索和检查代码，
也可以向用户提出具体修改方案。
禁止调用 write_file 修改任何文件。
"""

        system_message["content"] += "\n\n" + permission_note

        return [
            system_message,
            *recent_messages,
        ]

    def _trim_history(self) -> None:
        """清理过早的完整对话轮次。"""

        self.messages = [
            self.messages[0],
            *self._get_recent_turn_messages(),
        ]

    # =========================
    # 普通 Agent Loop
    # =========================

    def chat(
        self,
        user_input: str,
        allow_file_writes: bool = False,
    ) -> str:
        """执行一次普通 Agent 任务，必要时循环调用工具。"""

        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        original_history_length = len(self.messages)

        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:

            for step in range(MAX_AGENT_STEPS):

                print(
                    f"\n[Agent] 第 {step + 1} 轮模型调用"
                )

                llm_result = call_llm(
                    self._build_context_messages(
                        allow_file_writes
                    ),
                    tools=self.tool_registry.get_definitions(),
                )

                assistant_message = llm_result.get("message")

                finish_reason = llm_result.get("finish_reason")

                if not isinstance(assistant_message, dict):
                    raise RuntimeError(
                        "模型返回的消息格式不正确"
                    )

                self.messages.append(assistant_message)

                tool_calls = assistant_message.get("tool_calls") or []

                if tool_calls:

                    print(
                        f"[Agent] 模型请求调用 "
                        f"{len(tool_calls)} 个工具"
                    )

                    for tool_call in tool_calls:

                        tool_call_id = tool_call.get("id")

                        if (
                            not isinstance(tool_call_id, str)
                            or not tool_call_id
                        ):
                            raise RuntimeError(
                                "模型返回的工具调用缺少有效 ID"
                            )

                        result = self.tool_registry.execute(
                            tool_call,
                            allow_file_writes=allow_file_writes,
                        )

                        print("[Agent] 工具处理完成")

                        self.messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": result,
                        })

                    continue

                if finish_reason == "tool_calls":
                    raise RuntimeError(
                        "模型标记了工具调用，但没有返回工具列表"
                    )

                if finish_reason != "stop":
                    raise RuntimeError(
                        f"模型没有正常完成回答：{finish_reason}"
                    )

                response = assistant_message.get("content")

                if not isinstance(response, str):
                    raise RuntimeError(
                        "模型没有返回有效的文本回答"
                    )

                self._trim_history()

                return response

            raise RuntimeError(
                f"Agent 超过最大循环次数：{MAX_AGENT_STEPS}"
            )

        except Exception:

            # 发生异常时，回滚当前对话产生的消息。
            del self.messages[original_history_length:]

            raise

    # =========================
    # 自主代码修复循环
    # =========================

    def _run_repair_checks(self) -> list[dict]:
        """通过 ToolRegistry 执行固定的语法和单元测试命令。"""

        check_results = []

        for command in REPAIR_CHECK_COMMANDS:

            result = self.tool_registry.execute(
                {
                    "function": {
                        "name": "run_command",
                        "arguments": {
                            "command": command,
                        },
                    }
                },
                allow_file_writes=False,
            )

            passed = any(
                line.strip() == "执行状态：成功"
                for line in result.splitlines()
            )

            check_results.append({
                "command": command,
                "passed": passed,
                "output": result,
            })

        return check_results

    @staticmethod
    def _all_checks_passed(
        check_results: list[dict],
    ) -> bool:
        return bool(check_results) and all(
            item.get("passed") is True
            for item in check_results
        )

    @staticmethod
    def _build_repair_prompt(
        user_request: str,
        attempt_number: int,
        max_attempts: int,
        check_results: list[dict],
    ) -> str:
        details = []

        for item in check_results:

            status = (
                "通过" if item.get("passed") else "失败"
            )

            output = str(item.get("output", ""))

            if len(output) > MAX_REPAIR_OUTPUT_CHARS:
                output = (
                    output[:MAX_REPAIR_OUTPUT_CHARS]
                    + "\n[输出已截断]"
                )

            details.append(
                f"检查命令：{item.get('command')}\n"
                f"检查状态：{status}\n"
                f"实际执行结果：\n{output}"
            )

        return f"""
这是自主代码修复循环中的第 {attempt_number} 次修复尝试，
最多允许 {max_attempts} 次。

用户最初提出的代码任务：

{user_request}

刚才的自动检查没有全部通过，真实结果如下：

{chr(10).join(details)}

请根据失败输出定位错误，先读取相关代码，再只修改必要文件。

当前任务已获得文件写入授权。
修改后请使用 get_file_diff 检查差异。

不要通过删除或弱化测试来制造通过结果。
不要声称尚未验证的修改已经成功。

请实际尝试修复，下一轮会重新运行检查。
""".strip()

    @staticmethod
    def _format_check_summary(
        check_results: list[dict],
    ) -> str:
        lines = []

        for item in check_results:

            status = (
                "通过" if item.get("passed") else "未通过"
            )

            lines.append(
                f"- {item.get('command')}：{status}"
            )

            if not item.get("passed"):
                lines.append(
                    str(item.get("output", ""))
                )

        return "\n".join(lines)

    def repair_code(
        self,
        user_request: str,
        allow_file_writes: bool = False,
        max_repair_attempts: int = MAX_REPAIR_ATTEMPTS,
    ) -> str:
        """执行修改、检查、错误反馈和追加修复循环。"""

        if (
            not isinstance(user_request, str)
            or not user_request.strip()
        ):
            raise ValueError("代码修复任务不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        if not allow_file_writes:
            raise PermissionError(
                "自主代码修复需要明确的文件写入授权"
            )

        if (
            isinstance(max_repair_attempts, bool)
            or not isinstance(max_repair_attempts, int)
        ):
            raise TypeError(
                "max_repair_attempts 必须是整数"
            )

        if not 0 <= max_repair_attempts <= MAX_REPAIR_ATTEMPTS:
            raise ValueError(
                f"max_repair_attempts 必须在 0 到 "
                f"{MAX_REPAIR_ATTEMPTS} 之间"
            )

        initial_prompt = f"""
请完成下面的代码修改任务：

{user_request.strip()}

执行要求：
修改前先读取并理解相关代码；
只修改必要文件；
修改后检查 Diff。

系统会自动运行语法检查和单元测试，
失败时会将真实错误反馈给你继续修复。
""".strip()

        initial_response = self.chat(
            initial_prompt,
            allow_file_writes=True,
        )

        check_results = self._run_repair_checks()

        repair_attempts = 0
        repair_notes = []

        while (
            not self._all_checks_passed(check_results)
            and repair_attempts < max_repair_attempts
        ):

            repair_attempts += 1

            repair_response = self.chat(
                self._build_repair_prompt(
                    user_request=user_request,
                    attempt_number=repair_attempts,
                    max_attempts=max_repair_attempts,
                    check_results=check_results,
                ),
                allow_file_writes=True,
            )

            repair_notes.append(
                f"第 {repair_attempts} 次追加修复：\n"
                f"{repair_response}"
            )

            check_results = self._run_repair_checks()

        passed = self._all_checks_passed(check_results)

        lines = [
            f"自主代码修复结果：{'通过' if passed else '未通过'}",
            f"追加修复次数：{repair_attempts}/{max_repair_attempts}",
            "",
            "初次任务执行结果：",
            initial_response,
        ]

        if repair_notes:
            lines.extend([
                "",
                "修复过程：",
                *repair_notes,
            ])

        lines.extend([
            "",
            "最终检查结果：",
            self._format_check_summary(check_results),
        ])

        if not passed:
            lines.extend([
                "",
                "修复循环已停止。请检查错误信息和文件 Diff，"
                "再决定是否人工处理或恢复文件。",
            ])

        else:
            lines.extend([
                "",
                "所有配置的检查命令均返回成功；"
                "仍需结合实际需求进行人工验收。",
            ])

        return "\n".join(lines)

    # =========================
    # 持久化任务执行与恢复
    # =========================

    @staticmethod
    def _validate_max_replans(max_replans: int) -> None:
        if (
            isinstance(max_replans, bool)
            or not isinstance(max_replans, int)
        ):
            raise TypeError(
                "max_replans 必须是整数"
            )

        if not 0 <= max_replans <= MAX_TASK_REPLANS:
            raise ValueError(
                f"max_replans 必须在 0 到 "
                f"{MAX_TASK_REPLANS} 之间"
            )

    @staticmethod
    def _build_task_step_prompt(
        user_request: str,
        task_state: dict,
        step: dict,
    ) -> str:
        """为当前任务步骤构造专用的执行提示词。"""

        resume_note = ""

        if step.get("resume_check_required"):

            resume_note = """
特别注意：该步骤此前曾在程序中断或执行失败后恢复。

请先读取并检查当前项目文件和实际状态，
判断此前的操作是否已经部分或全部生效。

如果目标已经达到，不要重复执行可能产生副作用的操作；
如果尚未完成，再继续完成剩余工作。
"""

        previous_error = step.get("previous_error")

        error_note = (
            f"此前记录的错误：{previous_error}\n"
            if previous_error
            else ""
        )

        return f"""
你正在执行一个已经持久化的任务计划。

请只处理当前步骤，不要擅自跳到其他步骤。

用户原始任务：

{user_request}

总体目标：

{task_state['goal']}

计划版本：

{task_state['plan_version']}

当前步骤：

{step['number']} / {task_state['total_steps']}

当前步骤描述：

{step['description']}

预期结果：

{step['expected_result']}

{error_note}

{resume_note}

请根据现有代码和工具完成当前步骤。
完成后如实说明执行结果。
如果无法完成，说明实际原因，不要假装成功。
""".strip()

    def _execute_pending_task_steps(
        self,
        allow_file_writes: bool,
        max_replans: int,
        replan_count: int = 0,
    ) -> str:
        """执行待处理步骤；发生异常时尝试动态重新规划。"""

        while True:

            state = self.task_manager.get_state()

            pending_step = next(
                (
                    item
                    for item in state["steps"]
                    if item["status"] == "pending"
                ),
                None,
            )

            if pending_step is None:
                break

            step_number = pending_step["number"]

            self.task_manager.start_step(step_number)

            state = self.task_manager.get_state()

            step = state["steps"][step_number - 1]

            print(
                f"\n[Task] 开始执行第 "
                f"{step_number}/{state['total_steps']} 步："
                f"{step['description']}"
            )

            try:

                step_result = self.chat(
                    self._build_task_step_prompt(
                        user_request=state.get("user_request", ""),
                        task_state=state,
                        step=step,
                    ),
                    allow_file_writes=allow_file_writes,
                )

                self.task_manager.complete_step(
                    step_number,
                    step_result,
                )

                print(
                    f"[Task] 第 {step_number} 步"
                    f"已记录为 completed"
                )

            except Exception as exc:

                error_message = (
                    f"{type(exc).__name__}: {exc}"
                )

                failed_state = self.task_manager.fail_step(
                    step_number,
                    error_message,
                )

                print(
                    f"[Task] 第 {step_number} 步失败："
                    f"{error_message}"
                )

                if replan_count >= max_replans:
                    break

                try:

                    print(
                        "[Planner] 正在根据失败原因重新规划剩余任务"
                    )

                    new_plan = self.planner.replan_task(
                        user_request=failed_state.get(
                            "user_request", ""
                        ),
                        current_task_state=failed_state,
                        failure_reason=error_message,
                    )

                    self.task_manager.apply_replan(
                        new_plan,
                        reason=error_message,
                    )

                    replan_count += 1

                    print(
                        "[Planner] 已生成新计划，版本："
                        f"{self.task_manager.get_state()['plan_version']}"
                    )

                except Exception as replan_exc:

                    self.task_manager.record_replan_failure(
                        f"{type(replan_exc).__name__}: {replan_exc}"
                    )

                    print(
                        f"[Planner] 重新规划失败：{replan_exc}"
                    )

                    break

        return self._format_task_report(replan_count)

    def _format_task_report(
        self,
        replan_count: int = 0,
    ) -> str:
        """根据 TaskManager 的最终状态生成报告。"""

        state = self.task_manager.get_state()

        if state is None:
            return "当前没有任务状态。"

        status_labels = {
            "planned": "待执行",
            "running": "执行中",
            "completed": "已完成",
            "failed": "失败",
            "interrupted": "已中断",
            "pending": "待执行",
            "interrupted_step": "已中断",
        }

        lines = [
            f"任务 ID：{state['task_id']}",
            f"任务目标：{state['goal']}",
            f"任务状态：{status_labels.get(state['status'], state['status'])}",
            f"计划版本：{state['plan_version']}",
            f"重新规划次数（本次运行）：{replan_count}",
            f"完成步骤：{state['completed_steps']}/{state['total_steps']}",
            (
                f"Agent 已完成 {state['completed_steps']}/"
                f"{state['total_steps']} 个步骤的交互执行。"
            ),
            "",
            "步骤状态：",
        ]

        for step in state["steps"]:

            status = status_labels.get(
                step["status"],
                step["status"],
            )

            if step["status"] == "failed":

                lines.append(
                    f"[失败] 第 {step['number']}/"
                    f"{state['total_steps']} 步："
                    f"{step['description']}"
                )

            else:

                lines.append(
                    f"{step['number']}. [{status}] "
                    f"{step['description']}"
                )

            if step.get("error"):
                lines.append(
                    f"   错误：{step['error']}"
                )

            if step.get("result"):
                lines.append(
                    f"   执行结果：{step['result']}"
                )

        if state.get("replan_history"):

            lines.append("\n重新规划记录：")

            for index, event in enumerate(
                state["replan_history"],
                start=1,
            ):

                if event.get("replan_failed"):

                    lines.append(
                        f"{index}. 重新规划失败："
                        f"{event.get('error')}"
                    )

                else:

                    lines.append(
                        f"{index}. "
                        f"{event.get('reason', '根据执行情况调整计划')}"
                    )

        lines.append(
            "\n说明：completed 表示 Agent 正常返回了该步骤的执行结果，"
            "不等于预期结果已经通过独立验证。"
        )

        return "\n".join(lines)

    def plan_and_execute(
        self,
        user_input: str,
        allow_file_writes: bool = False,
        max_replans: int = MAX_TASK_REPLANS,
    ) -> str:
        """生成计划、保存任务，并执行；失败时可动态重新规划。"""

        if (
            not isinstance(user_input, str)
            or not user_input.strip()
        ):
            raise ValueError("用户任务不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        self._validate_max_replans(max_replans)

        print("\n[Planner] 正在分析任务并生成计划")

        plan = self.planner.create_plan(
            user_input.strip()
        )

        state = self.task_manager.create_task(
            plan,
            user_request=user_input.strip(),
        )

        print(
            f"[Task] 已创建并保存任务：{state['task_id']}"
        )

        for step in state["steps"]:

            print(
                f"[Planner] 第 {step['number']}/"
                f"{state['total_steps']} 步："
                f"{step['description']}"
            )

        return self._execute_pending_task_steps(
            allow_file_writes=allow_file_writes,
            max_replans=max_replans,
        )

    def resume_task(
        self,
        task_id: str,
        allow_file_writes: bool = False,
        max_replans: int = MAX_TASK_REPLANS,
    ) -> str:
        """
        加载历史任务并继续未完成步骤。

        恢复任务时必须重新确认文件写入权限，
        不沿用上一次运行时的授权。
        """

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        self._validate_max_replans(max_replans)

        state = self.task_manager.load_task(task_id)

        print(
            f"\n[Task] 已加载任务 {task_id}，"
            f"当前状态：{state['status']}"
        )

        if state["status"] == "completed":
            return self._format_task_report()

        self.task_manager.prepare_resume()

        print(
            "[Task] 已准备恢复；中断或失败步骤"
            "将先检查当前项目状态。"
        )

        return self._execute_pending_task_steps(
            allow_file_writes=allow_file_writes,
            max_replans=max_replans,
        )

    def get_task_state(self) -> dict | None:
        """读取当前 Agent 已加载任务的状态。"""

        return self.task_manager.get_state()

    def list_tasks(self) -> list[dict]:
        """列出本地保存的历史任务摘要。"""

        return self.task_manager.list_tasks()
