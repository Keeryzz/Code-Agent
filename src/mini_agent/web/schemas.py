
"""Web API 的请求与响应数据结构。"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    """普通对话请求。"""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=20000)
    allow_file_writes: bool = False

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message 不能为空")
        return value


class ChatResponse(BaseModel):
    """普通对话响应。"""

    response: str


class TaskRunRequest(BaseModel):
    """创建并执行 Coding Task 的请求。"""

    model_config = ConfigDict(extra="forbid")

    task: str = Field(min_length=1, max_length=20000)
    allow_file_writes: bool = False
    max_replans: int = Field(default=2, ge=0, le=2)

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("task 不能为空")
        return value


class TaskResumeRequest(BaseModel):
    """恢复历史任务的请求。"""

    model_config = ConfigDict(extra="forbid")

    allow_file_writes: bool = False
    max_replans: int = Field(default=2, ge=0, le=2)


class TaskRunResponse(BaseModel):
    """任务执行或恢复后的响应。"""

    task_id: str
    status: str
    report: str
    task: dict[str, Any]


class TaskListResponse(BaseModel):
    """历史任务列表响应。"""

    tasks: list[dict[str, Any]]


class TaskDetailResponse(BaseModel):
    """单个任务的完整状态响应。"""

    task: dict[str, Any]


class HealthResponse(BaseModel):
    """服务健康状态。"""

    status: str
    service: str
