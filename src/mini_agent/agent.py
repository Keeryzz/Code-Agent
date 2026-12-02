
from mini_agent.llm import call_llm
from mini_agent.tool_registry import ToolRegistry


SYSTEM_PROMPT = """
你是一个专业、严谨的 Code Agent。

你可以使用以下工具操作当前项目：

1. list_files：
   查看项目目录和文件结构。

2. read_file：
   读取项目中的文本文件，了解代码和文档内容。

3. write_file：
   创建或修改项目文件。
   只有用户明确要求创建或修改文件时才能使用。
   默认不能覆盖已有文件，除非用户明确要求修改或覆盖。

4. search_files：
   在项目文件中搜索关键词。

工作原则：

- 需要了解项目结构时，使用 list_files。
- 需要理解代码时，使用 read_file。
- 需要查找函数或变量时，使用 search_files。
- 修改代码前，优先使用 read_file 了解原有内容。
- 只有用户明确要求修改文件时才调用 write_file。
- 不要假装执行了没有实际执行的文件操作。
- 必须根据工具实际返回的结果回答用户。
- 不要尝试读取密钥、环境变量或敏感文件。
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

    def _build_context_messages(self) -> list[dict]:
        """
        构造发送给 LLM 的消息历史。
        """

        system_message = self.messages[0]

        recent_messages = self._get_recent_turn_messages()

        return [system_message, *recent_messages]

    def _trim_history(self) -> None:
        """
        清理过早的完整对话历史。
        """

        system_message = self.messages[0]

        recent_messages = self._get_recent_turn_messages()

        self.messages = [system_message, *recent_messages]

    def chat(self, user_input: str) -> str:
        """
        Agent 核心执行入口。

        接收用户输入，调用 LLM，
        根据模型结果执行工具，直到获得最终回答。
        """

        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        original_history_length = len(self.messages)

        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:

            # Agent Loop
            for step in range(MAX_AGENT_STEPS):

                print(f"\n[Agent] 第 {step + 1} 轮模型调用")

                context_messages = self._build_context_messages()

                # 向模型提供完整对话历史和工具定义
                llm_result = call_llm(
                    context_messages,
                    tools=self.tool_registry.get_definitions(),
                )

                assistant_message = llm_result["message"]
                finish_reason = llm_result.get("finish_reason")

                if not isinstance(assistant_message, dict):
                    raise RuntimeError("模型返回的消息格式不正确")

                # 保存模型的完整消息
                self.messages.append(assistant_message)

                tool_calls = assistant_message.get("tool_calls") or []

                # 模型请求调用工具
                if tool_calls:

                    print(
                        f"[Agent] 模型请求调用 {len(tool_calls)} 个工具"
                    )

                    for tool_call in tool_calls:

                        tool_call_id = tool_call.get("id")

                        if not isinstance(tool_call_id, str) or not tool_call_id:
                            raise RuntimeError(
                                "模型返回的工具调用缺少有效 ID"
                            )

                        # 通过注册表执行工具
                        result = self.tool_registry.execute(tool_call)

                        print("[Agent] 工具执行完成")

                        # 将工具执行结果反馈给 LLM
                        self.messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": result,
                        })

                    # 让模型根据工具结果继续处理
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

            # 当前任务失败时，回滚本次产生的消息
            del self.messages[original_history_length:]

            raise
