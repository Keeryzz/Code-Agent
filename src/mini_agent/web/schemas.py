"""Web API 的请求与响应数据结构。"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    """普通对话请求。"""
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=20000)
    conversation_id: str | None = None
    allow_file_writes: bool = False

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message 不能为空")
        return value

    @field_validator("conversation_id")
    @classmethod
    def validate_conversation_id(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or len(value) > 64):
            raise ValueError("conversation_id 格式无效")
        return value


class ChatResponse(BaseModel):
    """普通对话响应，包含可供后续请求复用的会话 ID。"""
    response: str
    conversation_id: str | None = None
    title: str | None = None


class ConversationListResponse(BaseModel):
    """统一历史列表。"""
    conversations: list[dict[str, Any]]


class ConversationDetailResponse(BaseModel):
    """统一历史详情。"""
    conversation: dict[str, Any]


class ConversationDeleteResponse(BaseModel):
    """历史删除结果。"""
    deleted: bool
    conversation_id: str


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