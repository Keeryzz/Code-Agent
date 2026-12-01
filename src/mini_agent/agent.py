
from mini_agent.llm import call_llm


# Agent 的系统提示词
SYSTEM_PROMPT = """
你是一个专业、严谨的 AI 助手。
请根据用户的问题提供清晰、准确的回答。
"""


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

    def chat(self, user_input: str) -> str:
        """
        处理用户输入，并保留多轮对话历史。

        参数：
            user_input: 用户输入的问题

        返回：
            str: 模型生成的回答
        """

        # 1. 检查用户输入
        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户输入不能为空")

        # 2. 将用户消息添加到历史记录
        self.messages.append({
            "role": "user",
            "content": user_input,
        })

        try:
            # 3. 将完整消息历史发送给 LLM
            response = call_llm(self.messages)

        except Exception:
            # 如果模型调用失败，移除本次用户消息
            self.messages.pop()
            raise

        # 4. 将模型回答保存到历史记录
        self.messages.append({
            "role": "assistant",
            "content": response,
        })

        # 5. 返回模型回答
        return response
