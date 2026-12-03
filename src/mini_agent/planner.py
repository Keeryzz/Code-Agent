
import json
from typing import Any

from mini_agent.llm import call_llm


# 一次任务最多拆分为 8 个步骤
MAX_PLAN_STEPS = 8


PLANNER_SYSTEM_PROMPT = f"""
你是 Code Agent 的任务规划器（Planner）。

你的职责是把用户的复杂任务拆解成清晰、有顺序、可执行的步骤。

你只负责制定计划，不执行工具、不修改文件、不运行命令。

规划要求：

1. 先明确用户真正想实现的目标。
2. 将任务拆解为 1 到 {MAX_PLAN_STEPS} 个步骤。
3. 步骤应按照依赖关系排序。
4. 每一步只包含一个主要目标。
5. 对每一步说明预期结果。
6. 不要虚构已经完成的操作。
7. 不要在计划中要求读取密钥、访问 .env 或其他敏感文件。
8. 避免无关重构和超出用户要求的任务。
9. 不要输出工具调用或任意 Shell 命令。

必须只输出有效 JSON，不要输出 Markdown 代码围栏或额外解释。

JSON 格式：

{{
    "goal": "任务的总体目标",
    "steps": [
        {{
            "description": "当前步骤要做什么",
            "expected_result": "完成后应该得到什么结果"
        }}
    ]
}}
"""


class Planner:
    """
    任务规划器。

    负责将用户任务拆解为结构化执行计划。
    """

    def create_plan(self, user_input: str) -> dict[str, Any]:
        """
        调用 LLM 生成任务计划。

        参数：
            user_input: 用户提出的原始任务

        返回：
            包含 goal 和 steps 的计划字典
        """

        if not isinstance(user_input, str):
            raise TypeError("user_input 必须是字符串")

        user_input = user_input.strip()

        if not user_input:
            raise ValueError("用户任务不能为空")

        # 1. 构造专门用于规划的消息
        messages = [
            {
                "role": "system",
                "content": PLANNER_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": (
                    "请为以下任务制定执行计划：\n\n"
                    f"{user_input}"
                ),
            },
        ]

        # 2. 调用 LLM
        result = call_llm(messages)

        message = result.get("message")
        finish_reason = result.get("finish_reason")

        if finish_reason != "stop":
            raise RuntimeError(
                f"Planner 未能正常生成计划：{finish_reason}"
            )

        if not isinstance(message, dict):
            raise RuntimeError(
                "Planner 返回的消息格式不正确"
            )

        content = message.get("content")

        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                "Planner 没有返回计划内容"
            )

        # 3. 解析模型返回的 JSON
        plan = self._parse_plan_json(content)

        # 4. 验证计划结构
        return self._validate_plan(plan)

    @staticmethod
    def _parse_plan_json(content: str) -> dict[str, Any]:
        """
        解析 LLM 返回的 JSON。

        兼容 Markdown 代码围栏和 JSON 前后的说明文字。
        """

        text = content.strip()

        # 兼容 ```json ... ``` 格式
        if text.startswith("```"):

            lines = text.splitlines()

            if lines and lines[0].startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            text = "\n".join(lines).strip()

        # 尝试提取 JSON 对象
        if not text.startswith("{"):

            start = text.find("{")
            end = text.rfind("}")

            if start == -1 or end <= start:
                raise RuntimeError(
                    "Planner 返回内容中没有有效 JSON 对象"
                )

            text = text[start:end + 1]

        try:

            plan = json.loads(text)

        except json.JSONDecodeError as exc:

            raise RuntimeError(
                f"Planner 返回的 JSON 无法解析：{exc}"
            ) from exc

        if not isinstance(plan, dict):
            raise RuntimeError(
                "Planner 返回的计划必须是 JSON 对象"
            )

        return plan

    @staticmethod
    def _validate_plan(
        plan: dict[str, Any]
    ) -> dict[str, Any]:
        """
        验证计划是否符合预期的数据结构。
        """

        goal = plan.get("goal")
        steps = plan.get("steps")

        # 检查任务目标
        if not isinstance(goal, str) or not goal.strip():
            raise RuntimeError(
                "任务计划缺少有效的 goal"
            )

        # 检查步骤列表
        if not isinstance(steps, list) or not steps:
            raise RuntimeError(
                "任务计划必须包含非空 steps 列表"
            )

        if len(steps) > MAX_PLAN_STEPS:
            raise RuntimeError(
                f"任务步骤过多：最多允许 {MAX_PLAN_STEPS} 步，"
                f"实际收到 {len(steps)} 步"
            )

        validated_steps = []

        # 逐个检查步骤
        for index, step in enumerate(steps, start=1):

            if not isinstance(step, dict):
                raise RuntimeError(
                    f"第 {index} 个计划步骤格式不正确"
                )

            description = step.get("description")
            expected_result = step.get("expected_result")

            if (
                not isinstance(description, str)
                or not description.strip()
            ):
                raise RuntimeError(
                    f"第 {index} 个步骤缺少 description"
                )

            if (
                not isinstance(expected_result, str)
                or not expected_result.strip()
            ):
                raise RuntimeError(
                    f"第 {index} 个步骤缺少 expected_result"
                )

            validated_steps.append({
                "description": description.strip(),
                "expected_result": expected_result.strip(),
            })

        # 返回标准化后的计划
        return {
            "goal": goal.strip(),
            "steps": validated_steps,
        }
