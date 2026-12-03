
import json

from mini_agent.tools import (
    list_files,
    read_file,
    write_file,
    search_files,
    run_command,
    get_file_diff,
    restore_file,
)


class ToolRegistry:

    def __init__(self):

        # Python 工具函数映射表
        self._tools = {
            "list_files": list_files,
            "read_file": read_file,
            "write_file": write_file,
            "search_files": search_files,
            "run_command": run_command,
            "get_file_diff": get_file_diff,
            "restore_file": restore_file,
        }

        # 提供给 LLM 的工具定义
        self._definitions = [

            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": "查看项目目录中的文件和文件夹。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"}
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
                    "description": "读取项目中的 UTF-8 文本文件。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"}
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
                        "创建或修改项目中的文本文件。"
                        "修改之前会自动备份原文件。"
                        "默认不允许覆盖已有文件。"
                        "只有获得用户授权后才能执行。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                            "overwrite": {"type": "boolean"},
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
                    "description": "在项目文本文件中搜索关键词。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "path": {"type": "string"},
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
                    "description": "运行白名单中的开发检查命令。",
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
                            }
                        },
                        "required": ["command"],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "get_file_diff",
                    "description": (
                        "查看文件最近一次修改前后的代码差异。"
                        "修改文件后应使用这个工具检查实际变化。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                        },
                        "required": ["path"],
                        "additionalProperties": False,
                    },
                },
            },

            {
                "type": "function",
                "function": {
                    "name": "restore_file",
                    "description": (
                        "将文件恢复到最近一次修改之前的状态。"
                        "这是一个会改变文件的操作，"
                        "只有用户明确要求恢复并获得写入授权后才能执行。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                        },
                        "required": ["path"],
                        "additionalProperties": False,
                    },
                },
            },
        ]

    def get_definitions(self) -> list[dict]:
        """
        返回所有工具定义，供 LLM 使用。
        """

        return self._definitions

    def execute(
        self,
        tool_call: dict,
        allow_file_writes: bool = False,
    ) -> str:
        """
        根据模型请求执行工具。

        文件写入和恢复操作需要用户授权。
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

        # 1. 查找工具函数
        tool_function = self._tools.get(tool_name)

        if tool_function is None:
            return f"工具不存在：{tool_name}"

        # 2. 对会修改文件的操作进行权限检查
        if tool_name in {"write_file", "restore_file"}:

            if not allow_file_writes:
                return (
                    f"{tool_name} 操作未获得用户授权，"
                    "没有执行任何文件修改。"
                )

        # 3. 解析模型传来的 JSON 参数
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

        # 4. 执行对应的 Python 函数
        try:

            result = tool_function(**arguments)

            return str(result)

        except Exception as exc:

            return (
                f"工具执行失败："
                f"{type(exc).__name__}: {exc}"
            )
