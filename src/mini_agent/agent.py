
from mini_agent.llm import call_llm
from mini_agent.tool_registry import ToolRegistry
from mini_agent.planner import Planner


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
根据真实执行结果和代码内容，解释错误原因，
提出具体的修改方案。

第四步：修改代码。
只有当前请求明确获得文件写入授权时，
才能使用 write_file。
没有授权时，只能分析和提出方案。

第五步：检查修改。
修改文件后，使用 get_file_diff 查看实际差异，
确认没有无关修改。

第六步：验证修改。
根据需要再次运行检查命令，
并根据真实执行结果判断是否修复成功。

工作原则：

- 不要假装执行了没有执行的操作。
- 不要把推测描述成已经验证的事实。
- 修改代码之前，先了解原有代码。
- 尽量保留原有结构，避免无关重构。
- 只修改与当前任务直接相关的文件。
- 不要访问密钥、环境变量或其他敏感文件。
- 只有用户明确要求恢复时，才能使用 restore_file。
- 必须根据工具实际返回的结果回答用户。
"""


# =========================
# Agent 基础配置
# =========================

MAX_HISTORY_TURNS = 10

# 一次 chat() 最多进行 10 轮模型调用
MAX_AGENT_STEPS = 10

# 自主代码修复的最大追加次数
MAX_REPAIR_ATTEMPTS = 3

# 发送给 LLM 的检查结果最大字符数
MAX_REPAIR_OUTPUT_CHARS = 12000

# 自主修复时固定执行的检查命令
REPAIR_CHECK_COMMANDS = (
    "python -m compileall -q src",
    "python -m unittest discover",
)


class Agent:

    def __init__(self):

        # 1. 初始化对话历史
        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

        # 2. 初始化工具注册表
        self.tool_registry = ToolRegistry()

        # 3. 初始化任务规划器
        self.planner = Planner()

    def _get_recent_turn_messages(self) -> list[dict]:
        """
        按完整用户对话轮次保留历史。
        """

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
        """
        构造本次发送给 LLM 的消息。

        根据当前任务的授权情况，
        临时添加文件写入权限说明。
        """

        system_message = self.messages[0]
        recent_messages = self._get_recent_turn_messages()

        # 复制系统消息，避免修改长期保存的原始提示词
        system_message = dict(system_message)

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
        """
        清理过早的完整对话历史。
        """

        system_message = self.messages[0]
        recent_messages = self._get_recent_turn_messages()

        self.messages = [
            system_message,
            *recent_messages,
        ]

    # =========================
    # 普通 Agent Loop
    # =========================

    def chat(
        self,
        user_input: str,
        allow_file_writes: bool = False,
    ) -> str:
        """
        Agent 核心执行入口。

        参数：
            user_input: 用户输入
            allow_file_writes: 当前任务是否获得文件写入授权

        返回：
            模型生成的最终回答
        """

        # 1. 检查用户输入
        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        # 保存当前任务开始前的消息长度
        original_history_length = len(self.messages)

        # 2. 保存用户消息
        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:

            # 3. Agent Loop
            for step in range(MAX_AGENT_STEPS):

                print(
                    f"\n[Agent] 第 {step + 1} 轮模型调用"
                )

                # 4. 构造当前上下文和权限说明
                context_messages = self._build_context_messages(
                    allow_file_writes=allow_file_writes
                )

                # 5. 调用 LLM
                llm_result = call_llm(
                    context_messages,
                    tools=self.tool_registry.get_definitions(),
                )

                assistant_message = llm_result["message"]

                finish_reason = llm_result.get("finish_reason")

                if not isinstance(assistant_message, dict):
                    raise RuntimeError(
                        "模型返回的消息格式不正确"
                    )

                # 6. 保存模型消息
                self.messages.append(assistant_message)

                tool_calls = assistant_message.get("tool_calls") or []

                # 7. 处理工具调用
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

                        # 8. 执行工具，并传递写入授权状态
                        result = self.tool_registry.execute(
                            tool_call,
                            allow_file_writes=allow_file_writes,
                        )

                        print("[Agent] 工具处理完成")

                        # 9. 将结果返回给模型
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

                # 10. 清理历史并返回最终回答
                self._trim_history()

                return response

            raise RuntimeError(
                f"Agent 超过最大循环次数：{MAX_AGENT_STEPS}"
            )

        except Exception:

            # 回滚本次任务产生的消息历史
            del self.messages[original_history_length:]

            raise

    # =========================
    # 自主代码修复循环
    # =========================

    def _run_repair_checks(self) -> list[dict]:
        """
        运行自主修复循环所需的固定检查命令。

        检查命令由程序固定执行，
        不让 LLM 自己决定检查命令。
        """

        checks = []

        for command in REPAIR_CHECK_COMMANDS:

            result = self.tool_registry.execute({
                "type": "function",
                "function": {
                    "name": "run_command",
                    "arguments": {
                        "command": command,
                    },
                },
            })

            passed = "执行状态：成功" in result

            checks.append({
                "command": command,
                "passed": passed,
                "output": result,
            })

        return checks

    @staticmethod
    def _format_repair_report(
        checks: list[dict],
        repair_attempts: int,
        max_repair_attempts: int,
    ) -> str:
        """
        将检查结果整理成用户可读的修复报告。
        """

        all_passed = bool(checks) and all(
            item.get("passed") is True
            for item in checks
        )

        status = "通过" if all_passed else "未通过"

        lines = [
            f"自主代码修复结果：{status}",
            f"追加修复次数：{repair_attempts}/{max_repair_attempts}",
            "",
            "自动检查详情：",
        ]

        for item in checks:

            check_status = (
                "通过" if item.get("passed") else "失败"
            )

            lines.append(
                f"\n[{check_status}] "
                f"{item.get('command', '未知命令')}"
            )

            lines.append(
                str(item.get("output", "无检查输出"))
            )

        if not all_passed:

            lines.append(
                "\n提示：达到本次修复次数上限后，"
                "检查仍未全部通过。"
                "请根据上面的错误信息进行人工检查。"
            )

        return "\n".join(lines)

    def repair_code(
        self,
        user_input: str,
        allow_file_writes: bool = False,
        max_repair_attempts: int = MAX_REPAIR_ATTEMPTS,
    ) -> str:
        """
        执行自主代码修复循环。

        流程：
        初次执行用户任务
        -> 自动检查
        -> 将错误反馈给 LLM
        -> 再次修改
        -> 重新检查

        max_repair_attempts 表示初次修改之后，
        允许追加修复的次数。
        """

        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        if not allow_file_writes:
            raise PermissionError(
                "自主代码修复会修改项目文件，"
                "必须明确设置 allow_file_writes=True。"
            )

        # bool 是 int 的子类，因此单独排除 bool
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

        # 第一次执行：根据用户要求修改代码
        print("\n[Repair] 开始执行用户任务")

        self.chat(
            user_input,
            allow_file_writes=True,
        )

        repair_attempts = 0

        checks = self._run_repair_checks()

        # 检查失败时，把错误信息反馈给 LLM
        while (
            not all(item["passed"] for item in checks)
            and repair_attempts < max_repair_attempts
        ):

            print(
                f"\n[Repair] 自动检查未通过，"
                f"开始第 {repair_attempts + 1} 次追加修复"
            )

            failure_details = []

            for item in checks:

                output = str(item["output"])

                if len(output) > MAX_REPAIR_OUTPUT_CHARS:

                    output = (
                        output[:MAX_REPAIR_OUTPUT_CHARS]
                        + "\n[检查输出过长，已截断]"
                    )

                failure_details.append(
                    f"检查命令：{item['command']}\n"
                    f"检查结果：{'通过' if item['passed'] else '失败'}\n"
                    f"执行输出：\n{output}"
                )

            repair_prompt = f"""
刚才的自动检查没有全部通过，请继续修复当前任务中的代码问题。

用户最初的任务：
{user_input}

本轮自动检查结果：
{chr(10).join(failure_details)}

请按照以下要求处理：

1. 先阅读相关代码，定位错误原因，不要只根据报错猜测。
2. 只修改与原始任务和当前错误直接相关的文件。
3. 当前任务已经获得文件写入授权，可以使用 write_file 修改代码。
4. 修改后使用 get_file_diff 检查实际差异。
5. 不要把尚未验证的修改描述为已经修复成功。
6. 不要自行扩大任务范围，也不要执行不在白名单中的命令。

请实际尝试修复，而不是仅仅向用户解释错误。
修复结束后简要说明修改了什么；我会再次自动运行检查。
"""

            self.chat(
                repair_prompt,
                allow_file_writes=True,
            )

            repair_attempts += 1

            checks = self._run_repair_checks()

        return self._format_repair_report(
            checks=checks,
            repair_attempts=repair_attempts,
            max_repair_attempts=max_repair_attempts,
        )

    # =========================
    # Planner 任务规划与执行
    # =========================

    def plan_and_execute(
        self,
        user_input: str,
        allow_file_writes: bool = False,
    ) -> str:
        """
        先生成任务计划，再按顺序执行每一步。

        参数：
            user_input: 用户的原始任务
            allow_file_writes: 是否允许 Agent 修改文件

        返回：
            任务计划和执行结果报告
        """

        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户任务不能为空")

        if not isinstance(allow_file_writes, bool):
            raise TypeError(
                "allow_file_writes 必须是布尔值"
            )

        # 1. 调用 Planner 生成计划
        print("\n[Planner] 正在分析任务并生成计划")

        plan = self.planner.create_plan(user_input)

        steps = plan["steps"]
        total_steps = len(steps)

        # 2. 整理计划报告
        report_lines = [
            f"任务目标：{plan['goal']}",
            "\n执行计划：",
        ]

        for index, step in enumerate(steps, start=1):

            report_lines.append(
                f"\n{index}. {step['description']}"
                f"\n   预期结果：{step['expected_result']}"
            )

        # 3. 在终端展示规划结果
        print(
            f"\n[Planner] 任务目标：{plan['goal']}"
        )

        for index, step in enumerate(steps, start=1):

            print(
                f"[Planner] 第 {index}/{total_steps} 步："
                f"{step['description']}"
            )

        report_lines.append("\n执行记录：")

        completed_steps = 0

        # 4. 按照计划顺序执行每个步骤
        for index, step in enumerate(steps, start=1):

            print(
                f"\n[Planner] 开始执行第 "
                f"{index}/{total_steps} 步"
            )

            # 5. 将当前计划步骤转换成 Agent 任务
            step_prompt = f"""
你正在按照一个已经生成的任务计划执行任务。

请只处理当前步骤，不要擅自跳到后续步骤。

用户原始任务：

{user_input}

总体目标：

{plan['goal']}

当前计划步骤：{index}/{total_steps}

{step['description']}

当前步骤的预期结果：

{step['expected_result']}

请根据现有代码和工具完成当前步骤。

完成后如实说明执行结果。
如果当前步骤无法完成，请说明原因，不要假装成功。
"""

            try:

                # 6. 复用原来的 Agent Loop
                step_result = self.chat(
                    step_prompt,
                    allow_file_writes=allow_file_writes,
                )

            except Exception as exc:

                # 当前步骤失败，停止后续步骤
                report_lines.append(
                    f"\n[失败] 第 {index}/{total_steps} 步："
                    f"{step['description']}"
                )

                report_lines.append(
                    f"错误：{type(exc).__name__}: {exc}"
                )

                break

            # 7. 保存当前步骤的执行反馈
            completed_steps += 1

            report_lines.append(
                f"\n[Agent 已返回结果] "
                f"第 {index}/{total_steps} 步："
                f"{step['description']}"
            )

            report_lines.append(
                f"执行反馈：{step_result}"
            )

        # 8. 汇总任务执行情况
        report_lines.append(
            f"\n计划执行情况：Agent 已完成 "
            f"{completed_steps}/{total_steps} 个步骤的交互执行。"
        )

        report_lines.append(
            "注意：步骤有返回结果不等于预期结果已被独立验证；"
            "仍需结合测试输出或人工检查确认。"
        )

        return "\n".join(report_lines)
