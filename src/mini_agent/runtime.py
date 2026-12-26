"""单次运行的事件、取消信号和人工审批，CLI 和 Web 共用。"""
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from mini_agent.config import PROJECT_ROOT
from mini_agent.usage import Meter


class Stopped(RuntimeError):
    pass


@dataclass
class Run:
    mode: str
    approve: object = None
    notify: object = None
    cancelled: object = None
    directory: Path = PROJECT_ROOT / "data" / "traces"
    id: str = field(default_factory=lambda: uuid4().hex)
    started: float = field(default_factory=monotonic)

    skill: str = "auto"
    active_skill: str | None = None
    meter: Meter = field(default_factory=Meter, repr=False)

    def emit(self, event, status, *, duration=0, step=None, metrics=None, context=None):
        # event/status 只能使用程序定义的标签。禁止写入参数、路径和模型内容。
        row = dict(event=event, status=status, mode=self.mode, step=step,
                   time=datetime.now(timezone.utc).isoformat(),
                   elapsed_ms=round((monotonic()-self.started)*1000),
                   duration_ms=round(duration*1000))
        if self.active_skill:
            row["skill"] = self.active_skill
        if context:
            row["context"] = context
        if metrics:
            row["metrics"] = metrics
        if self.notify:
            self.notify(row)
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with (self.directory / (self.id + ".jsonl")).open("a", encoding="utf8") as out:
                print(json.dumps(row, ensure_ascii=False), file=out)
        except OSError:
            # 记录失败不能导致已成功的操作被重试。
            if self.notify:
                self.notify(dict(row, event="trace", status="error"))


current = ContextVar("current_run", default=None)


def emit(*args, **kwargs):
    if run := current.get():
        run.emit(*args, **kwargs)


def checkpoint():
    run = current.get()
    if run and run.cancelled and run.cancelled():
        raise Stopped("用户已停止本次执行")


@contextmanager
def running(run):
    token = current.set(run)
    try:
        emit("run", "start")
        yield run
        checkpoint()
    except BaseException as exc:
        emit("run", "stopped" if isinstance(exc, Stopped) else "error")
        raise
    else:
        emit("run", "end")
    finally:
        current.reset(token)


@contextmanager
def timed(event):
    checkpoint()
    start = monotonic()
    emit(event, "start")
    metrics = {}
    try:
        yield metrics
    except Exception:
        emit(event, "error", duration=monotonic()-start)
        raise
    else:
        emit(event, "ok", duration=monotonic()-start, metrics=metrics)
    checkpoint()


def route(message, writable=False):
    """保守规则。无法确定意图时进入普通对话，不提升权限。"""
    if re.search(r"不要|不用|只读|仅分析|如何|怎么|为什么|解释|分析|[?？]", message):
        return "chat"
    if writable and re.search(r"修复|修好|fix\b|repair\b", message, re.I):
        return "repair"
    if re.search(r"分步|规划|重构|实现|新增|开发|refactor|implement", message, re.I):
        return "task"
    return "chat"


class LoopDetector:
    def __init__(self):
        self.last = None
        self.count = 0

    def observe(self, call, result):
        fn = call.get("function", {})
        if not isinstance(fn, dict):
            return ""
        args = fn.get("arguments", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                pass
        key = (fn.get("name"), args, result)
        self.count = self.count + 1 if key == self.last else 1
        self.last = key
        if self.count >= 5:
            emit("loop", "stopped")
            raise Stopped("连续五次调用相同工具且结果未变，已停止。请调整任务或检查工具。")
        if self.count >= 3:
            emit("loop", "warning")
            return "连续重复操作，未获得新信息。请更换参数、工具或说明阻碍。"
        return ""


def read_trace(key):
    """读取本地历史中最近一次执行的元数据，兼容没有轨迹的旧记录。"""
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}", key):
        return []
    path = PROJECT_ROOT / "data" / "traces" / (key + ".jsonl")
    try:
        if path.is_symlink() or path.stat().st_size > 4_000_000:
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    except (OSError, ValueError):
        return []
