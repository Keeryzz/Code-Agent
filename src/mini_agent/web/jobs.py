"""本机单用户执行通道。审批与查询独立于 AgentService 的会话锁。"""
from threading import Event, Lock, Thread
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field

from mini_agent.skill_registry import discover
from mini_agent.context_manager import BudgetExceeded
from mini_agent.runtime import Run, Stopped, checkpoint, route, running
from mini_agent.web.schemas import ChatRequest


class Start(ChatRequest):
    skill: str = Field(default="auto", min_length=1, max_length=64)
    mode: Literal["auto", "chat", "repair", "task", "resume"] = "auto"
    max_replans: int = Field(default=2, ge=0, le=2)


class Decision(BaseModel):
    ticket: str
    allow: bool


class Job:
    def __init__(self, request):
        self.request = request
        self.lock = Lock()
        self.stop = Event()
        self.answer = Event()
        self.pending = None
        self.allowed = False
        self.events = []
        self.status = "running"
        self.error = None
        self.result = None
        mode = request.mode
        if mode == "auto":
            mode = route(request.message, request.allow_file_writes)
        if mode == "repair" and not request.allow_file_writes:
            raise HTTPException(400, "修复模式需要开启逐次审批")
        if mode == "resume" and not request.conversation_id:
            raise HTTPException(400, "请选择要恢复的任务")
        if request.skill not in {"auto", "off"} and request.skill not in discover():
            raise HTTPException(400, "技能不存在，请刷新技能列表")
        self.run = Run(mode, self.approve, self.record, self.stop.is_set)
        self.run.skill = request.skill

    def record(self, row):
        with self.lock:
            self.events.append(row)

    def approve(self, preview):
        with self.lock:
            checkpoint()
            self.answer.clear()
            self.allowed = False
            self.pending = dict(preview, ticket=uuid4().hex)
        received = self.answer.wait(300)
        with self.lock:
            self.pending = None
            if not received:
                raise Stopped("审批等待超过五分钟，已停止")
            checkpoint()
            return self.allowed

    def decide(self, decision):
        with self.lock:
            if not self.pending or self.pending["ticket"] != decision.ticket:
                raise HTTPException(409, "该审批已失效")
            self.allowed = decision.allow
            self.pending = None
            self.answer.set()

    def cancel(self):
        with self.lock:
            self.stop.set()
            self.pending = None
            self.answer.set()

    def snapshot(self):
        with self.lock:
            return dict(id=self.run.id, mode=self.run.mode, status=self.status,
                        events=list(self.events), approval=self.pending,
                        result=self.result, error=self.error)

    def execute(self, service):
        req = self.request
        mode = self.run.mode
        with service._lock:
            service._require_model_access()
            agent = service._agent
            if hasattr(agent, "compact_count"):
                agent.compact_count = 0
            if hasattr(agent, "messages"):
                agent.messages = agent.messages[:1]
            try:
                checkpoint()
                if mode in ("chat", "repair"):
                    return service.chat_conversation(
                        req.message, req.conversation_id, req.allow_file_writes,
                        repair=mode == "repair",
                    )
                if mode == "resume":
                    return service.resume_task(req.conversation_id, req.allow_file_writes, req.max_replans)
                return service.run_task(req.message, req.allow_file_writes, req.max_replans)
            finally:
                if hasattr(agent, "messages"):
                    agent.messages = agent.messages[:1]

    def worker(self, service):
        result = error = None
        status = "done"
        try:
            with running(self.run):
                result = self.execute(service)
        except BudgetExceeded as exc:
            status, error = "error", str(exc)
        except Stopped as exc:
            status, error = "stopped", str(exc)
        except Exception as exc:
            status = "error"
            if "DEEPSEEK_API_KEY" in str(exc):
                error = "尚未配置模型密钥，请在本机配置后重启服务。"
            elif isinstance(exc, FileNotFoundError):
                error = "记录不存在，请刷新历史。"
            else:
                error = f"执行失败（{type(exc).__name__}），请检查模型连接及执行记录。"
        with self.lock:
            self.result, self.status, self.error = result, status, error
            self.request = None


def install_jobs(app):
    jobs = {}
    lock = Lock()

    def get(key):
        with lock:
            if key not in jobs:
                raise HTTPException(404, "运行已过期，请查看历史记录")
            return jobs[key]

    @app.get("/api/skills")
    def skills():
        return {"skills": [dict(name=item.name, description=item.description)
                           for item in discover().values()]}

    @app.post("/api/jobs", status_code=202)
    def start(request: Start):
        with lock:
            if any(j.status == "running" for j in jobs.values()):
                raise HTTPException(409, "已有请求正在运行，请等待或在原页面停止")
            job = Job(request)
            if len(jobs) >= 10:
                jobs.pop(next(iter(jobs)))
            jobs[job.run.id] = job
            Thread(target=job.worker, args=(app.state.agent_service,), daemon=True).start()
            return {"id": job.run.id}

    @app.get("/api/jobs/{key}")
    def poll(key: str):
        return get(key).snapshot()

    @app.post("/api/jobs/{key}/decision")
    def decide(key: str, decision: Decision):
        get(key).decide(decision)
        return {"received": True}

    @app.post("/api/jobs/{key}/stop")
    def cancel(key: str):
        get(key).cancel()
        return {"received": True}
