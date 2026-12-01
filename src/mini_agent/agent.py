
from mini_agent.llm import call_llm


# Agent 的系统提示词
SYSTEM_PROMPT = """
你是一个专业、严谨的 AI 助手。
请根据用户的问题提供清晰、准确的回答。
"""

# 最多保留的完整对话轮数
MAX_HISTORY_TURNS = 10


class Agent:

    def __init__(self):
        """
        初始化 Agent，创建自己的消息历史。
        """

        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

    def _build_context_messages(self) -> list[dict[str, str]]:
        """
        构造本次发送给 LLM 的消息列表。

        保留 system 消息和最近的对话历史。
        """

        system_message = self.messages[0]
        conversation_messages = self.messages[1:]

        # 当前 user 消息也要保留，因此最多取 2*N-1 条
        max_context_messages = MAX_HISTORY_TURNS * 2 - 1

        recent_messages = conversation_messages[-max_context_messages:]

        return [system_message, *recent_messages]

    def _trim_history(self) -> None:
        """
        将 Agent 自身保存的历史限制在最近 N 轮。
        """

        system_message = self.messages[0]
        conversation_messages = self.messages[1:]

        max_history_messages = MAX_HISTORY_TURNS * 2

        recent_messages = conversation_messages[-max_history_messages:]

        self.messages = [system_message, *recent_messages]

    def chat(self, user_input: str) -> str:
        """
        处理用户输入，保留多轮对话历史，
        并控制上下文长度。
        """

        # 1. 检查用户输入
        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        # 2. 保存用户消息
        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:
            # 3. 构造本次请求的上下文
            context_messages = self._build_context_messages()

            # 4. 调用 LLM
            response = call_llm(context_messages)

        except Exception:
            # 请求失败时，移除本次未完成的用户消息
            self.messages.pop()
            raise

        # 5. 保存模型回答
        self.messages.append({
            "role": "assistant",
            "content": response,
        })

        # 6. 清理过早的历史消息
        self._trim_history()

        return response
