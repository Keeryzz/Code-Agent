"""按模型响应统计用量。仅保留相邻请求的本地摘要，不向模型追加消息。"""
import hashlib
import json
import os
import sys
from dataclasses import dataclass


def _count(value):
    return value if type(value) is int and value >= 0 else None


def normalize_usage(raw):
    raw = raw if isinstance(raw, dict) else {}
    prompt = _count(raw.get("prompt_tokens"))
    output = _count(raw.get("completion_tokens"))
    total = _count(raw.get("total_tokens"))
    if total is None and prompt is not None and output is not None:
        total = prompt + output
    hit = _count(raw.get("prompt_cache_hit_tokens"))
    miss = _count(raw.get("prompt_cache_miss_tokens"))
    details = raw.get("prompt_tokens_details")
    if hit is None and isinstance(details, dict):
        hit = _count(details.get("cached_tokens"))
    if miss is None and prompt is not None and hit is not None and hit <= prompt:
        miss = prompt - hit
    if hit is None or miss is None or (prompt is not None and hit + miss != prompt):
        hit = miss = None
    return dict(input=prompt, output=output, total=total, hit=hit, miss=miss)


def _digest(value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf8")).digest()


@dataclass(frozen=True)
class Snapshot:
    messages: tuple
    tools: bytes
    system: bytes
    instructions: bytes

    @classmethod
    def capture(cls, messages, tools):
        first = messages[0] if messages else {}
        system = first.get("content") if first.get("role") == "system" else None
        rules = ""
        if isinstance(system, str):
            block = system.partition("<PROJECT_INSTRUCTIONS>")[2]
            rules = block.rpartition("</PROJECT_INSTRUCTIONS>")[0]
        return cls(tuple(map(_digest, messages)), _digest(tools or []),
                   _digest(system), _digest(rules))

    def compare(self, previous):
        info = dict(kind="first", count=len(self.messages))
        if previous is None:
            return info
        old, new = previous.messages, self.messages
        shared = 0
        for a, b in zip(old, new):
            if a != b:
                break
            shared += 1
        if shared < min(len(old), len(new)):
            kind = "changed"
        elif len(old) == len(new):
            kind = "same"
        else:
            kind = "append" if len(new) > len(old) else "shorter"
        return dict(kind=kind, count=len(new), previous=len(old), shared=shared,
                    system=self.system != previous.system,
                    tools=self.tools != previous.tools,
                    instructions=self.instructions != previous.instructions)


class Meter:
    def __init__(self):
        self.previous = None
        self.calls = 0
        self.sums = {}
        self.coverage = {}

    def record(self, messages, tools, raw):
        usage = normalize_usage(raw)
        snapshot = Snapshot.capture(messages, tools)
        prefix = snapshot.compare(self.previous)
        self.previous = snapshot
        self.calls += 1
        for name, value in usage.items():
            if value is not None:
                self.sums[name] = self.sums.get(name, 0) + value
                self.coverage[name] = self.coverage.get(name, 0) + 1
        cached = self.sums.get("hit", 0)
        measured = cached + self.sums.get("miss", 0)
        summary = dict(calls=self.calls, sums=self.sums.copy(), coverage=self.coverage.copy(),
                       rate=cached / measured if measured else None)
        report = dict(usage=usage, prefix=prefix, summary=summary)
        if os.getenv("CODE_AGENT_CONTEXT_DEBUG", "").lower() in {"1", "true", "on"}:
            print("[Usage / Prefix Debug]", json.dumps(report), file=sys.stderr)
        return report
