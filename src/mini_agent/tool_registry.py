
import json

from mini_agent.tools import (
    list_files,
    read_file,
    write_file,
    search_files,
    run_command,
)


class ToolRegistry:
    """
    工具注册表。

    负责管理工具、向 LLM 提供工具定义、
    根据模型请求执行工具。
    """

    def __init__(self):

        # Python 工具函数映射表
        self._tools = {
            "list_files": list_files,
            "read_file": read_file,
            "write_file": write_file,
            "search_files": search_files,
            "run_command": run_command,
        }

        # 提供给 LLM 的工具定义
        self._definitions = [

            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": (
                        "列出 Code Agent 项目工作目录中的文件和文件夹。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "相对于项目根目录的目录路径",
                            }
                        },
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": (
                        "读取项目工作目录中的 UTF-8 文本文件。"
                        "需要查看代码或文档时使用。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "相对于项目根目录的文件路径",
                            }
                        },
                        "required": ["path"],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "write_file",
                    "description": (
                        "在项目工作目录中创建或修改文本文件。"
                        "只有用户明确要求创建或修改文件时才使用。"
                        "默认不覆盖已有文件。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "相对于项目根目录的文件路径",
                            },
                            "content": {
                                "type": "string",
                                "description": "需要写入的完整文件内容",
                            },
                            "overwrite": {
                                "type": "boolean",
                                "description": "是否覆盖已有文件",
                            },
                        },
                        "required": ["path", "content"],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "search_files",
                    "description": (
                        "在项目文本文件中搜索关键词，"
                        "返回文件路径、行号和匹配内容。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "需要搜索的关键词",
                            },
                            "path": {
                                "type": "string",
                                "description": "搜索起始目录",
                            },
                        },
                        "required": ["query"],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "run_command",
                    "description": (
                        "运行项目允许的开发检查命令。"
                        "只能使用以下三个命令："
                        "python -m compileall -q src、"
                        "python -m unittest discover、"
                        "git status --short。"
                        "用户要求检查语法、运行测试或查看 Git 状态时使用。"
                        "不要尝试执行其他命令。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {
                                "type": "string",
                                "enum": [
                                    "python -m compileall -q src",
                                    "python -m unittest discover",
                                    "git status --short",
                                ],
                                "description": "需要执行的白名单命令",
                            }
                        },
                        "required": ["command"],
                        "additionalProperties": False,
                    },
                },
            },
        ]

    def get_definitions(self) -> list[dict]:
        """
        返回工具定义，供 LLM 使用。
        """

        return self._definitions

    def execute(self, tool_call: dict) -> str:
        """
        根据 LLM 返回的工具调用请求执行函数。
        """

        if not isinstance(tool_call, dict):
            return "工具调用格式错误"

        function_info = tool_call.get("function", {})

        if not isinstance(function_info, dict):
            return "工具函数信息格式错误"

        tool_name = function_info.get("name")
        arguments_text = function_info.get("arguments", "{}")

        if not isinstance(tool_name, str):
            return "工具名称无效"

        tool_function = self._tools.get(tool_name)

        if tool_function is None:
            return f"工具不存在：{tool_name}"

        try:
            if isinstance(arguments_text, str):
                arguments = json.loads(arguments_text)

            elif isinstance(arguments_text, dict):
                arguments = arguments_text

            else:
                return "工具参数格式错误"

        except json.JSONDecodeError as exc:
            return f"工具参数 JSON 解析失败：{exc}"

        if not isinstance(arguments, dict):
            return "工具参数必须是 JSON 对象"

        try:
            result = tool_function(**arguments)
            return str(result)

        except Exception as exc:
            return (
                f"工具执行失败："
                f"{type(exc).__name__}: {exc}"
            )
