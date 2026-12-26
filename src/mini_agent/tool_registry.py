from time import monotonic
from mini_agent.approval import confirm
from mini_agent.runtime import current, checkpoint, emit, Stopped
from mini_agent.tool_result import ToolResult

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
                    "description": "列出指定目录的直接子项，路径相对项目根目录，默认当前项目。",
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
                    "description": "读取项目内相对路径的 UTF-8 文本。长文件会截断，不能据此覆盖整份文件。",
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
                    "description": "按字面关键词定位文件与行号。修改前仍要读取目标文件。",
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
                    "description": "仅运行枚举中的检查命令，按退出码判断是否通过，禁止拼接其他命令。",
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

    def get_definitions(self, allow_file_writes=False):
        run = current.get()
        hidden = set()
        if not allow_file_writes:
            hidden.update(("write_file", "restore_file"))
        if not run or not run.approve:
            hidden.add("restore_file")
        return [d for d in self._definitions if d["function"]["name"] not in hidden]

    def execute(self, tool_call, allow_file_writes=False):
        """兼容旧的文本调用方。"""
        result = self.execute_result(tool_call, allow_file_writes)
        return result.content or result.error or ""

    def execute_result(self, tool_call, allow_file_writes=False):
        checkpoint()
        fn = tool_call.get("function") if isinstance(tool_call, dict) else None
        if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
            return ToolResult.failure("工具调用格式错误")
        name = fn["name"]
        if name not in self._tools:
            emit("unknown_tool", "error")
            return ToolResult.failure(f"工具不存在：{name}")
        start = monotonic()
        emit(name, "start")
        try:
            args = fn.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            if not isinstance(args, dict):
                raise ValueError("工具参数必须是 JSON 对象")
            if name in ("write_file", "restore_file"):
                if not allow_file_writes:
                    raise PermissionError(f"{name} 操作未获得用户授权")
                confirm(name, args)
            checkpoint()
            value = self._tools[name](**args)
            result = value if isinstance(value, ToolResult) else ToolResult(True, str(value))
        except Stopped:
            raise
        except Exception as exc:
            result = ToolResult.failure(f"工具执行失败：{type(exc).__name__}: {exc}")
        emit(name, "ok" if result.success else "error", duration=monotonic()-start)
        return result
