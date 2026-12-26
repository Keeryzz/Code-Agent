"""固定题库，独立上下文。预演走真实的消息构建与工具循环，不连接模型。"""
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from mini_agent.agent import Agent, SYSTEM_PROMPT
from mini_agent.config import PROJECT_ROOT, require_api_key
from mini_agent.context_manager import Budget
from mini_agent.llm import MODEL
from mini_agent.prompt_manager import render
from mini_agent.runtime import Run, running
from mini_agent.tool_registry import ToolRegistry


@dataclass(frozen=True)
class Case:
    title: str
    question: str
    source: str
    expected: object

    @property
    def prompt(self):
        return (self.question + "\n请先用 read_file 读取 demo.py。只返回一个 JSON 对象，"
                '唯一字段为 answer，值采用题目要求的类型。不需要修改文件或输出解释。')


CASES = (
    Case("代码审查", "审查代码。找出产生共享可变默认值的参数，返回参数名字符串。",
         "def collect(value, log=None, rows=[]):\n    rows.append(value)\n    return rows", "rows"),
    Case("故障定位", "定位异常。调用 ratio([4, 0]) 时会抛出什么异常？返回 Python 异常类名字符串。",
         "def ratio(xs):\n    return xs[0] / xs[-1]", "ZeroDivisionError"),
    Case("边界测试", "补写测试。输入限非负整数，目标是 age >= 18。返回能暴露错误的最小年龄整数。",
         "def adult(age):\n    return age > 18", 18),
    Case("重构兼容", "重构前确定原始行为。返回 normalize('  Ab-C  ') 的结果字符串。",
         "def normalize(s):\n    return s.strip().lower().replace('-', '_')", "ab_c"),
)
VARIANTS = {"A": "基础提示词", "B": "结构化提示词", "C": "结构化 + 自动技能"}
REPORTS = PROJECT_ROOT / "data" / "evaluations"
MAX_CALLS = 4


class FixtureTools(ToolRegistry):
    def __init__(self, case):
        super().__init__()
        self.calls = 0
        self.read = False
        self.source = case.source
        self._tools = {"read_file": self.read_demo}
        self._definitions = [d for d in self._definitions if d["function"]["name"] == "read_file"]

    def read_demo(self, path):
        if path not in ("demo.py", "./demo.py"):
            raise FileNotFoundError("本题只提供 demo.py")
        self.read = True
        return self.source

    def execute_result(self, tool_call, allow_file_writes=False):
        self.calls += 1
        return super().execute_result(tool_call, False)


class Trial(Agent):
    def __init__(self, case, variant, live):
        super().__init__()
        self.live = live
        self.calls = 0
        self.prompt_id = None
        self.messages[0]["content"] = render("baseline") if variant == "A" else SYSTEM_PROMPT
        self.tool_registry = FixtureTools(case)

    def load_project_instructions(self):
        return "评测环境只提供一个只读文件 demo.py。"

    def _request_model(self, messages, tools):
        if self.calls >= MAX_CALLS:
            raise RuntimeError("达到评测调用上限")
        if not self.calls:
            data = json.dumps([messages[0], tools], ensure_ascii=False)
            self.prompt_id = hashlib.sha256(data.encode()).hexdigest()[:12]
        self.calls += 1
        if self.live:
            return super()._request_model(messages, tools)
        if self.calls == 1:
            call = dict(id="demo", type="function",
                        function=dict(name="read_file", arguments='{"path":"demo.py"}'))
            return dict(message=dict(role="assistant", content=None, tool_calls=[call]),
                        finish_reason="tool_calls")
        return dict(message=dict(role="assistant", content="离线预演"), finish_reason="stop")


def grade(case, text, read):
    if not read:
        return "未读取文件"
    try:
        parsed = json.loads(text)
    except ValueError:
        return "JSON 无效"
    if not isinstance(parsed, dict) or set(parsed) != {"answer"}:
        return "字段不符"
    value = parsed["answer"]
    if type(value) is not type(case.expected) or value != case.expected:
        return "答案或类型不符"
    return "通过"


def trial(case, variant, live, directory):
    agent = Trial(case, variant, live)
    events = []
    run = Run("eval", skill="auto" if variant == "C" else "off",
              notify=events.append, directory=directory)
    start = monotonic()
    try:
        with running(run):
            text = agent.chat(case.prompt)
        outcome = grade(case, text, agent.tool_registry.read) if live else "预演"
    except Exception as exc:
        outcome = "异常 " + type(exc).__name__
    elapsed = round((monotonic() - start) * 1000)
    contexts = [e["context"] for e in events if "context" in e][:agent.calls]
    return dict(case=case.title, variant=variant, skill=run.active_skill, prompt_id=agent.prompt_id,
                outcome=outcome, calls=agent.calls, tools=agent.tool_registry.calls,
                ms=elapsed if live else None, estimated=sum(c["used"] for c in contexts),
                saved=sum(c["saved"] for c in contexts),
                sums=run.meter.sums, coverage=run.meter.coverage)


def summarize(rows, live):
    result = []
    for variant, title in VARIANTS.items():
        group = [r for r in rows if r["variant"] == variant]
        calls = sum(r["calls"] for r in group)
        def total(key):
            return sum(r[key] for r in group)
        def measured(key):
            if not calls or sum(r["coverage"].get(key, 0) for r in group) != calls:
                return None
            return sum(r["sums"].get(key, 0) for r in group)
        hit, miss = measured("hit"), measured("miss")
        rate = hit / (hit + miss) if hit is not None and miss is not None and hit + miss else None
        result.append(dict(variant=variant, title=title, count=len(group), calls=calls,
                           passed=sum(r["outcome"] == "通过" for r in group) if live else None,
                           errors=sum(r["outcome"].startswith("异常") for r in group),
                           estimated=total("estimated"), saved=total("saved"), tools=total("tools"),
                           input=measured("input"), output=measured("output"), rate=rate,
                           ms=total("ms") if live else None))
    return result


def evaluate(live=False, repeat=1, directory=None):
    if type(repeat) is not int or not 1 <= repeat <= 5:
        raise ValueError("重复次数范围为 1 到 5")
    if live:
        require_api_key()
    directory = Path(directory or REPORTS)
    key = uuid4().hex
    rows = []
    variants = list(VARIANTS)
    for cycle in range(repeat):
        for index, case in enumerate(CASES):
            # 轮换顺序，降低固定顺序对缓存和延迟的影响。
            offset = (cycle + index) % len(variants)
            for variant in variants[offset:] + variants[:offset]:
                row = trial(case, variant, live, directory / key)
                rows.append(dict(row, cycle=cycle+1))
    suite = json.dumps([[c.prompt, c.source, c.expected] for c in CASES], ensure_ascii=False)
    suite_id = hashlib.sha256(suite.encode()).hexdigest()[:12]
    report = dict(id=key, suite_id=suite_id, time=datetime.now(timezone.utc).isoformat(), live=live,
                  model=MODEL if live else None, repeat=repeat, budget=vars(Budget.configured()),
                  summary=summarize(rows, live), rows=rows)
    dest = directory / (key + ".json")
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(dest)
    return report


def recent(directory=None):
    paths = sorted(Path(directory or REPORTS).glob("*.json"), key=lambda p:p.stat().st_mtime, reverse=True)
    reports = []
    for path in paths[:10]:
        if path.is_symlink() or len(path.stem) != 32:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf8"))
            if isinstance(data, dict) and data.get("id") == path.stem:
                reports.append(data)
        except (OSError, ValueError):
            continue
    return reports
