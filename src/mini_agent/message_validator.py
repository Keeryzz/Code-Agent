"""检查本项目使用的文本 Chat Completions 消息协议。"""
import json


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_calls(calls):
    """整批检查，避免先执行了前面的写操作才发现后续调用无效。"""
    if not isinstance(calls, list) or not calls:
        raise ValueError("tool_calls 必须是非空列表")
    ids = set()
    for call in calls:
        if not isinstance(call, dict) or not _text(call.get("id")):
            raise ValueError("工具调用缺少有效 ID")
        if call["id"] in ids:
            raise ValueError("同一批工具调用 ID 重复")
        ids.add(call["id"])
        fn = call.get("function")
        if (call.get("type", "function") != "function"
                or not isinstance(fn, dict) or not _text(fn.get("name"))):
            raise ValueError("工具调用函数格式无效")
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                raise ValueError("工具参数不是有效 JSON") from None
        if not isinstance(args, dict):
            raise ValueError("工具参数必须是 JSON 对象")
    return ids


def validate_messages(messages):
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages 不能为空")
    pending = set()
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise ValueError(f"消息 [{index}] 必须是对象")
        role = message.get("role")
        content = message.get("content")
        calls = message.get("tool_calls")
        if role not in ("system", "developer", "user", "assistant", "tool"):
            raise ValueError(f"消息 [{index}] 角色无效")
        if pending and role != "tool":
            raise ValueError(f"消息 [{index}] 前缺少 {len(pending)} 条工具结果")
        if calls is not None and role != "assistant":
            raise ValueError(f"消息 [{index}] 不能发起工具调用")
        if role != "tool" and "tool_call_id" in message:
            raise ValueError(f"消息 [{index}] 不能携带 tool_call_id")
        if role == "assistant" and calls:
            pending = validate_calls(calls)
            if content is None:
                continue
        elif calls is not None and not isinstance(calls, list):
            raise ValueError(f"消息 [{index}] 工具调用格式无效")
        if not isinstance(content, str):
            raise ValueError(f"消息 [{index}] 正文必须是字符串")
        if role == "tool":
            key = message.get("tool_call_id")
            if not _text(key) or key not in pending:
                raise ValueError(f"消息 [{index}] 工具结果孤立或重复")
            pending.remove(key)
    if pending:
        raise ValueError(f"缺少 {len(pending)} 条工具结果")


def canonical_call(call):
    """统一工具调用的字段与参数编码顺序，恢复时使用同一表示。"""
    fn = call["function"]
    args = fn["arguments"]
    if isinstance(args, str):
        args = json.loads(args)
    return {
        "id": call["id"],
        "type": "function",
        "function": {
            "name": fn["name"],
            "arguments": json.dumps(args, ensure_ascii=False, separators=(",", ":")),
        },
    }
