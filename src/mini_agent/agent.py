
from mini_agent.llm import call_llm
from mini_agent.tool_registry import ToolRegistry


SYSTEM_PROMPT = """
你是一个专业、严谨的 Code Agent。

你拥有以下工具：

1. list_files：查看项目目录。
2. read_file：读取项目文件。
3. write_file：创建或修改项目文件。
4. search_files：搜索项目内容。
5. run_command：执行允许的开发检查命令。

你的代码分析与修复工作流程：

第一步：了解代码。
需要分析某个文件时，优先使用 read_file。

第二步：检查问题。
根据用户要求使用 run_command 运行语法检查或测试。

第三步：分析错误。
根据真实执行结果和代码内容，解释错误原因，
提出具体的修改方案。

第四步：修改代码。
只有当前请求明确获得文件写入授权时，
才能使用 write_file。
没有授权时，只能分析和提出方案。

第五步：验证修改。
修改完成后，根据需要再次运行检查命令，
并根据真实执行结果判断是否修复成功。

工作原则：

- 不要假装执行了没有执行的操作。
- 不要把推测描述成已经验证的事实。
- 修改代码之前，先了解原有代码。
- 尽量保留原有结构，避免无关重构。
- 只修改与当前任务直接相关的文件。
- 不要访问密钥、环境变量或其他敏感文件。
- 必须根据工具实际返回的结果回答用户。
"""


MAX_HISTORY_TURNS = 10
MAX_AGENT_STEPS = 5


class Agent:

    def __init__(self):

        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

        self.tool_registry = ToolRegistry()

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

                        if not isinstance(tool_call_id, str) or not tool_call_id:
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
