
import json

from mini_agent.tools import (
    list_files,
    read_file,
    write_file,
    search_files,
    run_command,
)


class ToolRegistry:

    def __init__(self):
        """
        初始化工具注册表。
        """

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
                    "description": "查看项目目录中的文件和文件夹。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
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
                    "description": "读取项目中的 UTF-8 文本文件。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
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
                        "在项目中创建或修改文件。"
                        "只有用户明确授权时才允许执行。"
                        "默认不能覆盖已有文件。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                            },
                            "content": {
                                "type": "string",
                            },
                            "overwrite": {
                                "type": "boolean",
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
                    "description": "在项目文本文件中搜索关键词。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                            },
                            "path": {
                                "type": "string",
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
                        "运行白名单中的开发检查命令。"
                        "仅支持 Python 语法检查、unittest 和 Git 状态检查。"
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
        返回所有工具定义，供 LLM 使用。
        """

        return self._definitions

    def execute(
        self,
        tool_call: dict,
        allow_file_writes: bool = False,
    ) -> str:
        """
        根据 LLM 返回的工具调用请求执行对应函数。

        参数：
            tool_call: 模型生成的工具调用请求
            allow_file_writes: 当前任务是否允许写入文件

        返回：
            工具执行结果
        """

        # 1. 检查工具调用结构
        if not isinstance(tool_call, dict):
            return "工具调用格式错误"

        function_info = tool_call.get("function", {})

        if not isinstance(function_info, dict):
            return "工具函数信息格式错误"

        tool_name = function_info.get("name")

        arguments_text = function_info.get("arguments", "{}")

        if not isinstance(tool_name, str):
            return "工具名称无效"

        # 2. 根据工具名称查找 Python 函数
        tool_function = self._tools.get(tool_name)

        if tool_function is None:
            return f"工具不存在：{tool_name}"

        # 3. 检查文件写入权限
        if tool_name == "write_file" and not allow_file_writes:
            return (
                "文件修改未获得用户授权，"
                "本次没有执行任何写入操作。"
                "请先向用户说明修改方案并等待明确授权。"
            )

        # 4. 解析模型生成的 JSON 参数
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

        # 5. 执行对应的 Python 函数
        try:

            result = tool_function(**arguments)

            return str(result)

        except Exception as exc:

            return (
                f"工具执行失败："
                f"{type(exc).__name__}: {exc}"
            )
