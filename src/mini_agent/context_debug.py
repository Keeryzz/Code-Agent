"""只读统计一次模型请求，不记录原文或工具参数。"""

import json
import os
import sys
from collections import Counter


def _json_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def debug_context(messages, tools=None):
    if os.getenv("CODE_AGENT_CONTEXT_DEBUG", "").lower() not in {"1", "true", "on"}:
        return

    lines = [f"[Context Debug] messages={len(messages)} tools={len(tools or [])}"]
    totals = Counter()
    seen = {}
    bodies = []
    for index, message in enumerate(messages):
        role = message.get("role")
        if role not in ("system", "user", "assistant", "tool", "developer"):
            role = "other"
        body = message.get("content") or ""
        if not isinstance(body, str):
            body = json.dumps(body, ensure_ascii=False)
        bodies.append(body)
        calls = message.get("tool_calls") or []
        size = len(body) + (_json_size(calls) if calls else 0)
        totals[role] += size
        lines.append(f"  [{index}] {role} chars={size} calls={len(calls)}")
        if body.strip():
            first = seen.setdefault(body, index)
            if first != index:
                lines.append(f"  重复正文 [{first}] -> [{index}]")

    # 项目规范可能嵌在不同的提示词中，无法通过整条消息相等发现。
    if bodies and messages[0].get("role") == "system":
        instructions = bodies[0].partition("<PROJECT_INSTRUCTIONS>")[2]
        instructions = instructions.rpartition("</PROJECT_INSTRUCTIONS>")[0].strip()
        if instructions:
            lines.append(f"  项目指令 chars={len(instructions)}（已计入 system）")
            for index, body in enumerate(bodies):
                if body.count(instructions) > (1 if index == 0 else 0):
                    lines.append(f"  重复项目指令 [0] -> [{index}]")

    totals["tools"] = _json_size(tools) if tools else 0
    lines.append("  chars " + " ".join(f"{k}={v}" for k, v in totals.items())
                 + f" total={sum(totals.values())}")
    print("\n".join(lines), file=sys.stderr)
