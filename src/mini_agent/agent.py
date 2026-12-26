import json
from mini_agent.prompt_manager import render, reference
from functools import wraps
from mini_agent.message_validator import canonical_call, validate_calls
from mini_agent.runtime import checkpoint, current, emit, LoopDetector, Stopped
from mini_agent.skill_registry import choose
from mini_agent.verifier import verify
from mini_agent.context_manager import Budget, BudgetExceeded, compact_history, prepare

from mini_agent.llm import call_llm
from mini_agent.tool_registry import ToolRegistry
from mini_agent.planner import Planner
from mini_agent.task_manager import TaskManager
from mini_agent.task_storage import TaskStorage

from mini_agent.project_analyzer import ProjectAnalyzer
from mini_agent.code_search import CodeSearch
from mini_agent.codebase_context import CodebaseContext
from mini_agent.project_instructions import ProjectInstructions


SYSTEM_PROMPT = render("system")


# =========================
# Agent 基础配置
# =========================

MAX_HISTORY_TURNS = 60
MAX_AGENT_STEPS = 20

MAX_REPAIR_ATTEMPTS = 3
MAX_REPAIR_OUTPUT_CHARS = 12000

MAX_TASK_REPLANS = 2

REPAIR_CHECK_COMMANDS = (
    "python -m compileall -q src",
    "python -m unittest discover",
)


def instruction_scope(method):
    """规划、重规划和嵌套 chat 共用一次运行的指令，下次用户请求重新加载。"""
    @wraps(method)
    def scoped(self, *args, **kwargs):
        if self._instruction_scope is not None:
            return method(self, *args, **kwargs)
        self._instruction_scope = {}
        try:
            return method(self, *args, **kwargs)
        finally:
            self._instruction_scope = None
    return scoped


class Agent:

    def __init__(
        self,
        task_storage: TaskStorage | None = None,
    ):

        self.compact_count = 0
        self._instruction_scope = None
        self.changes = set()
        self.failures = set()
        # 1. 对话历史
        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

        # 2. 工具系统
        self.tool_registry = ToolRegistry()

        # 3. 任务规划模块
        self.planner = Planner()

        # 4. 任务状态与持久化
        self.task_manager = TaskManager(
            storage=task_storage
        )

        # 5. 项目分析模块
        self.project_analyzer = ProjectAnalyzer()

        # 6. 代码搜索模块
        self.code_search = CodeSearch(
            root=self.project_analyzer.root
        )

        # 7. 项目上下文构建模块
        self.codebase_context = CodebaseContext(
            analyzer=self.project_analyzer,
            code_search=self.code_search,
        )

    # =========================
    # 项目理解与代码搜索
    # =========================

    def analyze_project(self) -> dict:
        """
        分析当前项目结构。

        返回：
            项目文件、Python 模块、类、函数、
            导入关系和解析错误。
        """

        return self.project_analyzer.analyze()

    def search_code(
        self,
        query: str,
        path: str | None = None,
        max_results: int = 20,
    ) -> list[dict]:
        """按关键词搜索项目文本文件。"""

        return self.code_search.search(
            query=query,
            path=path,
            max_results=max_results,
        )

    def search_symbols(
        self,
        name: str,
        path: str | None = None,
        max_results: int = 20,
    ) -> list[dict]:
        """通过 AST 查找类、函数和方法定义。"""

        return self.code_search.search_symbols(
            name=name,
            path=path,
            max_results=max_results,
        )

    def build_code_context(
        self,
        query: str,
        max_chars: int = 12000,
        max_results: int = 8,
    ) -> str:
        """根据任务描述生成项目上下文。"""

        return self.codebase_context.build_context(
            query=query,
            max_chars=max_chars,
            max_results=max_results,
        )

    def _request_model(self, messages, tools):
        return call_llm(messages, tools=tools)

    def _select_skill(self, request, previous=None):
        # 嵌套的 chat 使用外层用户任务，不对错误日志、计划步骤再次路由。
        scope = self._instruction_scope
        if "guidance" in scope:
            return
        run = current.get()
        preference = run.skill if run else "auto"
        if preference == "auto" and previous:
            preference = previous
        skill = choose(request, preference)
        scope["guidance"] = skill.guidance() if skill else ""
        scope["skill"] = skill.name if skill else "off"
        if run:
            run.active_skill = skill.name if skill else None
            if skill:
                emit("skill", "selected")
                if not run.notify:
                    print(f"[Skill] {skill.name}")

    def _instructions(self):
        scope = self._instruction_scope
        if scope is None:
            return self.load_project_instructions()
        if "text" not in scope:
            scope["text"] = self.load_project_instructions()
        return scope["text"]

    def load_project_instructions(self) -> str:
        """读取当前项目中的 AGENTS.md 项目指令。"""

        return ProjectInstructions(
            self.project_analyzer.root
        ).load()

    # =========================
    # 上下文管理
    # =========================

    @staticmethod
    def _show_status(status, stats):
        emit("context", "ready", context={**status, **stats})
        run = current.get()
        if not run or not run.notify:
            phase = f"步骤 {status['step']}/{status['steps']} · " if "step" in status else ""
            print(f"[状态] {phase}轮次 {status['round']}/{status['limit']} · 工具 {status['tools']} · "
                  f"修改 {status['changed']} · 异常 {status['errors']} · "
                  f"{'写入需授权' if status['writes'] else '只读'} · "
                  f"约 {stats['used']}/{stats['window']} Token · 节省约 {stats['saved']}")

    def compact(self):
        """只改变下一轮发送的上下文，不删除原始记录。"""
        _, count = compact_history(self.messages[1:])
        if count <= self.compact_count:
            return 0
        self.compact_count = count
        return count

    def _build_context_messages(
        self,
        allow_file_writes: bool = False,
    ) -> list[dict]:
        """构造当前请求的消息和权限说明。"""

        system_message = dict(self.messages[0])

        sections = [
            system_message["content"],
            render("project", instructions=reference(self._instructions())),
            render("writable" if allow_file_writes else "readonly"),
        ]
        guidance = (self._instruction_scope or {}).get("guidance")
        if guidance:
            sections.insert(-1, guidance)
        system_message["content"] = "\n\n".join(sections)
        return [system_message, *self.messages[1:]]

    def _trim_history(self):
        # CLI 长时间运行只保留有限数量的原始轮次。
        if getattr(self, "web_history", False):
            return
        count = sum(m["role"] == "user" for m in self.messages)
        if count > MAX_HISTORY_TURNS:
            reduced, n = compact_history(self.messages[1:], count - MAX_HISTORY_TURNS // 2)
            if n:
                self.messages = [self.messages[0], *reduced]
                self.compact_count = max(0, self.compact_count - n)

    # =========================
    # 普通 Agent Loop
    # =========================

    @instruction_scope
    def chat(
        self,
        user_input: str,
        allow_file_writes: bool = False,
    ) -> str:
        """执行一次普通 Agent 任务，必要时循环调用工具。"""

        if not isinstance(user_input, str):
            raise TypeError(
                "user_input 必须是字符串"
            )

        user_input = user_input.strip()

        if not user_input:
            raise ValueError(
                "用户输入不能为空"
            )

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        self._select_skill(user_input)
        detector = LoopDetector()
        self.changes.clear()
        self.failures.clear()
        saved_count = self.compact_count
        original_history_length = len(self.messages)

        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:

            budget = Budget.configured()
            calls = 0
            definitions = self.tool_registry.get_definitions(allow_file_writes)
            for step in range(MAX_AGENT_STEPS):

                messages, stats = prepare(
                    self._build_context_messages(allow_file_writes), definitions,
                    budget, self.compact_count,
                )
                self.compact_count = max(self.compact_count, stats["folded"])
                status = dict(round=step+1, limit=MAX_AGENT_STEPS, tools=calls,
                              writes=allow_file_writes, changed=len(self.changes),
                              errors=len(self.failures), **self._instruction_scope.get("progress", {}))
                self._show_status(status, stats)
                llm_result = self._request_model(messages, definitions)

                assistant_message = llm_result.get("message")

                finish_reason = llm_result.get("finish_reason")

                if not isinstance(assistant_message, dict):
                    raise RuntimeError(
                        "模型返回的消息格式不正确"
                    )

                if assistant_message.get("role") != "assistant":
                    raise RuntimeError("模型返回的消息角色无效")
                tool_calls = assistant_message.get("tool_calls")
                if tool_calls is not None and tool_calls != []:
                    validate_calls(tool_calls)
                    if finish_reason not in ("tool_calls", "stop"):
                        raise RuntimeError("模型未完整返回工具调用")
                    if not isinstance(assistant_message.get("content"), (str, type(None))):
                        raise ValueError("工具调用消息正文无效")
                    tool_calls = [canonical_call(call) for call in tool_calls]
                    assistant_message = {
                        "role": "assistant", "content": assistant_message.get("content"),
                        "tool_calls": tool_calls,
                        **{k: v for k, v in assistant_message.items()
                           if k not in {"role", "content", "tool_calls"} and v is not None},
                    }
                self.messages.append(assistant_message)
                if tool_calls:
                    if not current.get() or not current.get().notify:
                        print(f"[Agent] 模型请求调用 {len(tool_calls)} 个工具")

                    for tool_call in tool_calls:

                        tool_call_id = tool_call["id"]
                        result = self.tool_registry.execute_result(
                            tool_call,
                            allow_file_writes=allow_file_writes,
                        )

                        calls += 1
                        warning = detector.observe(tool_call, result)
                        fn = tool_call.get("function")
                        name = fn.get("name") if isinstance(fn, dict) else None
                        if not isinstance(name, str):
                            raise RuntimeError("模型返回的工具名称无效")
                        if result.success:
                            self.failures.discard(name)
                            if name in {"write_file", "restore_file"}:
                                args = fn["arguments"]
                                if isinstance(args, str):
                                    args = json.loads(args)
                                self.changes.add(args["path"])
                        elif name in {"write_file", "restore_file", "run_command"}:
                            self.failures.add(name)
                        checkpoint()

                        progress = dict(status, tools=calls, changed=len(self.changes),
                                        errors=len(self.failures), remaining=MAX_AGENT_STEPS-step-1,
                                        previous_input=stats["used"], window=budget.window)
                        self.messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": result.for_model(warning, progress),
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

            # 回滚本次请求产生的消息历史
            self.compact_count = saved_count
            del self.messages[original_history_length:]

            raise

    # =========================
    # 自主代码修复循环
    # =========================

    def _run_repair_checks(self) -> list[dict]:
        """执行固定的语法和单元测试命令。"""

        checks = []

        for command in REPAIR_CHECK_COMMANDS:

            result = self.tool_registry.execute_result(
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

            checks.append({
                "command": command,
                "passed": result.success,
                "output": result.content or result.error,
            })

        return checks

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
                "通过"
                if item.get("passed")
                else "失败"
            )

            output = str(
                item.get("output", "")
            )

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

        return render(
            "repair", attempt_number=attempt_number, max_attempts=max_attempts,
            user_request=user_request, details=reference("\n".join(details)),
        )

    @instruction_scope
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
            raise ValueError(
                "代码修复任务不能为空"
            )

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

        self._select_skill(user_request)
        initial_response = self.chat(
            render("repair_start", request=user_request.strip()),
            allow_file_writes=True,
        )

        if self.failures.intersection({"restore_file", "write_file"}):
            return "文件操作未成功，停止自动修复。请检查权限或执行记录。"
        checks = self._run_repair_checks()

        repair_attempts = 0
        repair_notes = []

        while (
            not self._all_checks_passed(checks)
            and repair_attempts < max_repair_attempts
        ):

            repair_attempts += 1

            repair_response = self.chat(
                self._build_repair_prompt(
                    user_request,
                    repair_attempts,
                    max_repair_attempts,
                    checks,
                ),
                allow_file_writes=True,
            )

            repair_notes.append(
                f"第 {repair_attempts} 次追加修复：\n"
                f"{repair_response}"
            )

            if self.failures.intersection({"restore_file", "write_file"}):
                return "文件操作未成功，停止自动修复。请检查权限或执行记录。"
            checks = self._run_repair_checks()

        passed = self._all_checks_passed(checks)
        emit("verify", "passed" if passed else "failed")

        lines = [
            f"自主代码修复结果：{'通过' if passed else '未通过'}",
            (
                f"追加修复次数："
                f"{repair_attempts}/{max_repair_attempts}"
            ),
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
        ])

        for item in checks:

            lines.append(
                f"- {item['command']}："
                f"{'通过' if item['passed'] else '未通过'}"
            )

            if not item["passed"]:
                lines.append(
                    str(item["output"])
                )

        if not passed:

            lines.append(
                "修复循环已停止，请检查错误信息和文件 Diff。"
            )

        else:

            lines.append(
                "所有配置的检查命令均返回成功；"
                "仍需结合实际需求进行人工验收。"
            )

        return "\n".join(lines)

    # =========================
    # 持久化任务执行与动态重新规划
    # =========================

    @staticmethod
    def _validate_max_replans(
        max_replans: int,
    ) -> None:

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
        project_context: str,
    ) -> str:
        """组合步骤和代码上下文。项目指令由 chat 的系统消息统一提供。"""

        resume_note = ""

        if step.get("resume_check_required"):

            resume_note = render("resume")

        previous_error = step.get("previous_error")

        error_note = (
            f"此前记录的错误：{previous_error}"
            if previous_error
            else ""
        )

        return render(
            "task_step", user_request=user_request, goal=task_state["goal"],
            plan_version=task_state["plan_version"], number=step["number"],
            total_steps=task_state["total_steps"], description=step["description"],
            expected_result=step["expected_result"], error_note=reference(error_note),
            resume_note=resume_note, project_context=reference(project_context),
        )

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

            checkpoint()
            self._instruction_scope["progress"] = dict(step=step_number, steps=state["total_steps"])
            emit("step", "start", step=step_number)
            self.changes.clear()
            self.failures.clear()
            self.task_manager.start_step(step_number)

            state = self.task_manager.get_state()

            step = state["steps"][step_number - 1]

            print(
                f"\n[Task] 开始执行第 "
                f"{step_number}/{state['total_steps']} 步："
                f"{step['description']}"
            )

            try:

                # 每个步骤开始前重新构建上下文，
                # 使后续步骤能看到之前修改后的项目结构。
                context_query = (
                    f"{state.get('user_request', '')}\n"
                    f"{step['description']}\n"
                    f"{step['expected_result']}"
                )

                project_context = self.build_code_context(
                    context_query,
                    max_chars=8000,
                    max_results=6,
                )

                step_result = self.chat(
                    self._build_task_step_prompt(
                        user_request=state.get(
                            "user_request",
                            "",
                        ),
                        task_state=state,
                        step=step,
                        project_context=project_context,
                    ),
                    allow_file_writes=allow_file_writes,
                )

                checkpoint()
                verdict, note = verify(self.changes, self.failures, self._run_repair_checks)
                checkpoint()
                emit("verify", verdict, step=step_number)
                self.task_manager.record_verification(step_number, verdict, note)
                if verdict == "failed":
                    raise RuntimeError(note)
                self.task_manager.complete_step(
                    step_number,
                    step_result,
                )

                print(
                    f"[Task] 第 {step_number} 步"
                    "已记录为 completed"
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

                if isinstance(exc, (Stopped, BudgetExceeded)):
                    raise
                if replan_count >= max_replans:
                    break

                try:

                    print(
                        "[Planner] 正在根据失败原因"
                        "重新规划剩余任务"
                    )

                    replan_context = self.build_code_context(
                        (
                            f"{failed_state.get('user_request', '')}\n"
                            f"{error_message}"
                        ),
                        max_chars=8000,
                        max_results=6,
                    )

                    emit("replan", "start")
                    new_plan = self.planner.replan_task(
                        user_request=failed_state.get(
                            "user_request",
                            "",
                        ),
                        current_task_state=failed_state,
                        failure_reason=error_message,
                        project_context=replan_context,
                        project_instructions=self._instructions(),
                        guidance=self._instruction_scope["guidance"],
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

                except Stopped:
                    raise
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
            (
                f"任务状态："
                f"{status_labels.get(state['status'], state['status'])}"
            ),
            f"计划版本：{state['plan_version']}",
            f"重新规划次数（本次运行）：{replan_count}",
            (
                f"Agent 已完成 {state['completed_steps']}/"
                f"{state['total_steps']} 个步骤"
            ),
            (
                f"完成步骤：{state['completed_steps']}/"
                f"{state['total_steps']}"
            ),
            "",
            "步骤状态：",
        ]

        for step in state["steps"]:

            status = status_labels.get(
                step["status"],
                step["status"],
            )

            lines.append(
                f"{step['number']}. [{status}] "
                f"{step['description']}"
            )

            if step.get("verification"):
                lines.append(f"   验证：{step['verification']['note']}")
            if step.get("error"):
                lines.append(
                    f"   错误：{step['error']}"
                )

            if step.get("result"):
                lines.append(
                    f"   执行结果：{step['result']}"
                )

        replan_history = state.get("replan_history", [])

        if replan_history:
            lines.extend(["", "重新规划记录："])

            for index, record in enumerate(replan_history, start=1):
                if record.get("replan_failed"):
                    lines.append(
                        f"{index}. 重新规划失败：{record.get('error', '未知原因')}"
                    )
                else:
                    lines.append(
                        f"{index}. 重新规划成功：{record.get('reason', '未记录原因')}"
                    )

        lines.append(
            "\n说明：completed 表示 Agent 正常返回了该步骤的执行结果，"
            "不等于预期结果已经通过独立验证。"
        )

        return "\n".join(lines)

    @instruction_scope
    def plan_and_execute(
        self,
        user_input: str,
        allow_file_writes: bool = False,
        max_replans: int = MAX_TASK_REPLANS,
    ) -> str:
        """分析项目、生成计划、保存任务并执行。"""

        if (
            not isinstance(user_input, str)
            or not user_input.strip()
        ):
            raise ValueError(
                "用户任务不能为空"
            )

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        self._validate_max_replans(max_replans)

        # 1. 分析项目，并构建当前任务的上下文
        print(
            "\n[ProjectAnalyzer] 正在分析项目结构"
        )

        project_context = self.build_code_context(
            user_input.strip(),
            max_chars=12000,
            max_results=8,
        )

        # 2. Planner 结合项目上下文制定计划
        print(
            "[Planner] 正在结合项目上下文生成任务计划"
        )

        project_instructions = self._instructions()

        self._select_skill(user_input)
        plan = self.planner.create_plan(
            user_input.strip(),
            project_context=project_context,
            project_instructions=project_instructions,
            guidance=self._instruction_scope["guidance"],
        )

        # 3. 创建并保存任务
        state = self.task_manager.create_task(
            plan,
            user_request=user_input.strip(),
            skill=self._instruction_scope["skill"],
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

        # 4. 执行任务步骤
        return self._execute_pending_task_steps(
            allow_file_writes=allow_file_writes,
            max_replans=max_replans,
        )

    @instruction_scope
    def resume_task(
        self,
        task_id: str,
        allow_file_writes: bool = False,
        max_replans: int = MAX_TASK_REPLANS,
    ) -> str:
        """加载历史任务并恢复未完成步骤。"""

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

        # 恢复前先标记中断或失败步骤，
        # 并要求执行 Agent 核验当前项目现场。
        self._select_skill(state.get("user_request", ""), state.get("skill"))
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
