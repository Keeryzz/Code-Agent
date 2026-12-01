
from mini_agent.llm import call_llm


# Agent 的系统提示词
SYSTEM_PROMPT = """
你是一个专业、严谨的 AI 助手。
请根据用户的问题提供清晰、准确的回答。
"""


def run_agent(user_input: str) -> str:
    """
    Agent 的基础运行函数。

    参数：
        user_input: 用户输入的问题

    返回：
        Agent 最终生成的回答
    """

    # 1. 检查用户输入
    if not isinstance(user_input, str):
        raise TypeError("user_input 必须是字符串")

    user_input = user_input.strip()

    if not user_input:
        raise ValueError("用户输入不能为空")

    # 2. 组织对话消息
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": user_input,
        },
    ]

    # 3. 调用 LLM，获取模型回答
    response = call_llm(messages)

    # 4. 返回结果
    return response
