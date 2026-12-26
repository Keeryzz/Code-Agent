"""只持久化只读引用与结果摘要。恢复时不执行历史命令或写操作。"""
import hashlib
import json
from pathlib import Path

from mini_agent import tools
from mini_agent.message_validator import canonical_call, validate_calls, validate_messages
from mini_agent.tool_result import ToolResult

MAX_RESULT = 4096
MAX_HISTORY_CHARS = 16384
MAX_CALLS = 16
NAMES = {"read_file", "list_files", "search_files", "get_file_diff",
         "write_file", "restore_file", "run_command"}


def _digest(content):
    return hashlib.sha256(content.encode("utf8")).hexdigest()


def _reference(call, result):
    fn = call["function"]
    name = fn["name"]
    if name not in {"read_file", "list_files"} or len(call["id"]) > 128:
        return None
    args = fn["arguments"]
    parsed = json.loads(args) if isinstance(args, str) else args
    if set(parsed) - {"path"} or ("path" not in parsed and name == "read_file"):
        return None
    path = parsed.get("path", ".")
    if not isinstance(path, str) or len(path) > 512 or Path(path).is_absolute():
        return None
    if not isinstance(args, str):
        args = json.dumps(args, ensure_ascii=False)
    if len(args) > 1024:
        return None
    ref = {"id": call["id"], "name": name, "arguments": args,
           "digest": _digest(result)}
    progress = json.loads(result).get("agent_status")
    if progress:
        ref["progress"] = progress
    return ref


def remember(messages):
    """提取最近一轮的完整工具批次，严格限制额外存储量。"""
    start = next((i for i in range(len(messages)-1, -1, -1)
                  if messages[i].get("role") == "user"), len(messages))
    turn = messages[start:]
    groups = []
    for i, msg in enumerate(turn):
        calls = msg.get("tool_calls")
        if not calls:
            continue
        results = {m["tool_call_id"]: m["content"] for m in turn[i+1:i+1+len(calls)]
                   if m.get("role") == "tool"}
        refs, summary = [], []
        for call in calls[:MAX_CALLS]:
            name = call["function"]["name"]
            text = results.get(call["id"], "")
            try:
                result = json.loads(text)
                ok = isinstance(result, dict) and result.get("success") is True
            except ValueError:
                ok = False
            summary.append([name if name in NAMES else "unknown", ok])
            if ok and len(text) <= MAX_RESULT:
                ref = _reference(call, text)
                if ref:
                    refs.append(ref)
        if len(refs) == len(calls) and msg.get("content") in (None, ""):
            groups.append({"refs": refs, "empty": msg.get("content") == ""})
        else:
            groups.append({"summary": summary})
    return groups[-MAX_CALLS:]


def _read(ref):
    name = ref["name"]
    fn = {"name": name, "arguments": ref["arguments"]}
    call = {"id": ref["id"], "function": fn}
    validate_calls([call])
    args = json.loads(fn["arguments"])
    if name not in {"read_file", "list_files"} or set(args) - {"path"}:
        raise ValueError("无效引用")
    path = args.get("path", ".")
    if not isinstance(path, str) or len(path) > 512 or (name == "read_file" and "path" not in args):
        raise ValueError("路径无效")
    try:
        # 通过原工具重验工作区边界与敏感文件限制，仅传回与当时一致的结果。
        reader = tools.read_file if name == "read_file" else tools.list_files
        text = ToolResult(True, reader(path)).for_model(progress=ref.get("progress"))
        valid = len(text) <= MAX_RESULT and _digest(text) == ref["digest"]
    except (OSError, ValueError, RuntimeError):
        valid = False
    if not valid:
        text = ToolResult.failure("历史结果已失效，文件或目录可能已变化。需要时请重新读取。").for_model()
    return canonical_call(call), dict(role="tool", tool_call_id=call["id"], content=text)


def restore(record, turns):
    """从最近到最早分配预算，整组保留，旧会话与损坏的引用回退到可见文本。"""
    remaining, budget = MAX_CALLS, MAX_HISTORY_CHARS
    history = record.get("tool_history", {})
    chunks = []
    for index in range(len(record["messages"])-1, -1, -1):
        item = record["messages"][index]
        role, text = item.get("role"), item.get("content")
        if role not in ("user", "assistant") or not isinstance(text, str):
            continue
        # 失败或取消的请求可能只保存了用户输入。不要把它再次当作待执行指令。
        if role == "user" and (not chunks or chunks[-1][-1]["role"] != "assistant"):
            continue
        chunk = [{"role": role, "content": text}]
        notes = []
        if role == "assistant" and isinstance(history, dict):
            groups = history.get(str(index), [])
            if isinstance(groups, list):
                for group in reversed(groups[-MAX_CALLS:]):
                    if not remaining or budget <= 0:
                        break
                    try:
                        if "summary" in group:
                            names = [name + (" 成功" if ok else " 失败")
                                     for name, ok in group["summary"][:remaining] if name in NAMES]
                            if names:
                                note = "\n[历史工具摘要，未保留原始参数和结果] " + "、".join(names)
                                if len(note) <= budget:
                                    notes.append(note)
                                    remaining -= len(names)
                                    budget -= len(note)
                            continue
                        refs = group["refs"]
                        if not isinstance(refs, list) or not 0 < len(refs) <= remaining:
                            continue
                        remaining -= len(refs)
                        pairs = [_read(ref) for ref in refs]
                        batch = [dict(role="assistant", content="" if group.get("empty") else None,
                                      tool_calls=[pair[0] for pair in pairs])]
                        batch.extend(pair[1] for pair in pairs)
                        validate_messages(batch)
                        size = len(json.dumps(batch, ensure_ascii=False))
                        if size <= budget:
                            chunk[:0] = batch
                            budget -= size
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
        chunk[-1]["content"] += "".join(reversed(notes))
        chunks.append(chunk)
        if role == "user":
            turns -= 1
            if turns <= 0:
                break
    return [message for chunk in reversed(chunks) for message in chunk]
