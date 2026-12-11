
"""FastAPI 应用入口、HTTP 路由和静态前端页面。"""

from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from mini_agent.web.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    TaskDetailResponse,
    TaskListResponse,
    TaskResumeRequest,
    TaskRunRequest,
    TaskRunResponse,
)
from mini_agent.web.service import AgentService


STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"


def _raise_api_error(exc: Exception) -> None:
    """将业务层异常转换成合适的 HTTP 状态码。"""

    if isinstance(exc, FileNotFoundError):
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    if isinstance(exc, ValueError):
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    if isinstance(exc, RuntimeError):
        message = str(exc)

        if message.startswith("尚未配置 DEEPSEEK_API_KEY"):
            raise HTTPException(
                status_code=503,
                detail="服务尚未配置模型 API Key",
            ) from exc

        raise HTTPException(
            status_code=409,
            detail=message,
        ) from exc

    raise HTTPException(
        status_code=500,
        detail="服务器内部错误",
    ) from exc


def create_app(service: AgentService | None = None) -> FastAPI:
    """创建 FastAPI 应用；允许注入服务以便进行接口测试。"""

    application = FastAPI(
        title="Code Agent API",
        description="本机 Code Agent 的 HTTP 接口和 Web 前端",
        version="0.2.0",
    )

    application.state.agent_service = service or AgentService()

    # 静态资源统一通过 /static/ 路径访问。
    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static",
    )

    @application.get("/", include_in_schema=False)
    def frontend():
        """返回 Web 前端首页。"""

        if not INDEX_FILE.is_file():
            raise HTTPException(
                status_code=404,
                detail="Web 前端文件不存在",
            )

        return FileResponse(INDEX_FILE)

    @application.get(
        "/api/health",
        response_model=HealthResponse,
    )
    def health_check():
        return {
            "status": "ok",
            "service": "code-agent",
        }

    @application.post(
        "/api/chat",
        response_model=ChatResponse,
    )
    def chat(request: ChatRequest):
        try:
            response = application.state.agent_service.chat(
                request.message,
                allow_file_writes=request.allow_file_writes,
            )
            return {"response": response}

        except Exception as exc:
            _raise_api_error(exc)

    @application.post(
        "/api/tasks",
        response_model=TaskRunResponse,
    )
    def create_task(request: TaskRunRequest):
        try:
            return application.state.agent_service.run_task(
                request.task,
                allow_file_writes=request.allow_file_writes,
                max_replans=request.max_replans,
            )

        except Exception as exc:
            _raise_api_error(exc)

    @application.get(
        "/api/tasks",
        response_model=TaskListResponse,
    )
    def list_tasks():
        try:
            return {
                "tasks": application.state.agent_service.list_tasks()
            }

        except Exception as exc:
            _raise_api_error(exc)

    @application.get(
        "/api/tasks/{task_id}",
        response_model=TaskDetailResponse,
    )
    def get_task(task_id: str):
        try:
            return {
                "task": application.state.agent_service.get_task(task_id)
            }

        except Exception as exc:
            _raise_api_error(exc)

    @application.post(
        "/api/tasks/{task_id}/resume",
        response_model=TaskRunResponse,
    )
    def resume_task(
        task_id: str,
        request: TaskResumeRequest,
    ):
        try:
            return application.state.agent_service.resume_task(
                task_id,
                allow_file_writes=request.allow_file_writes,
                max_replans=request.max_replans,
            )

        except Exception as exc:
            _raise_api_error(exc)

    return application


app = create_app()


if __name__ == "__main__":
    # 第一版只允许本机访问，不开放局域网或公网。
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=False,
    )
