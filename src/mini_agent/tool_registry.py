
import json

from mini_agent.tools import list_files


class ToolRegistry:
    """
    工具注册表。

    负责：
    1. 管理工具函数
    2. 向 LLM 提供工具定义
    3. 根据模型的请求执行对应工具
    """

    def __init__(self):
        self._tools = {
            "list_files": list_files,
        }

        # 提供给 LLM 的工具说明
        self._definitions = [
            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": (
                        "List files and directories inside the "
                        "Code Agent project workspace. "
                        "Use this when you need to inspect project files."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": (
                                    "Directory path relative to "
                                    "the project root. Defaults to '.'"
                                ),
                            }
                        },
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            }
        ]

    def get_definitions(self) -> list[dict]:
        """
        返回工具定义，供 LLM 使用。
        """

        return self._definitions

    def execute(self, tool_call: dict) -> str:
        """
        根据 LLM 返回的工具调用请求执行工具。

        参数：
            tool_call: 模型生成的工具调用信息

        返回：
            工具执行结果
        """

        function_info = tool_call.get("function", {})

        tool_name = function_info.get("name")
        arguments_text = function_info.get("arguments", "{}")

        # 检查工具是否存在
        tool_function = self._tools.get(tool_name)

        if tool_function is None:
            return f"工具不存在：{tool_name}"

        # 解析模型生成的 JSON 参数
        try:
            if isinstance(arguments_text, str):
                arguments = json.loads(arguments_text)
            else:
                arguments = arguments_text

        except json.JSONDecodeError as exc:
            return f"工具参数 JSON 解析失败：{exc}"

        if not isinstance(arguments, dict):
            return "工具参数必须是 JSON 对象"

        # 执行工具
        try:
            result = tool_function(**arguments)
            return str(result)

        except Exception as exc:
            return f"工具执行失败：{type(exc).__name__}: {exc}"
