"""Centralized application configuration for the Code Agent CLI and Web app."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASKS_DIR = PROJECT_ROOT / "data" / "tasks"


@dataclass(frozen=True)
class AppConfig:
    """Non-secret runtime settings.

    API keys are deliberately not stored in this object so they are not
    accidentally printed in configuration summaries or logs.
    """

    project_root: Path
    tasks_dir: Path
    api_base_url: str
    model: str
    request_timeout_seconds: float
    log_level: str

    @property
    def has_api_key(self) -> bool:
        return bool(os.getenv("DEEPSEEK_API_KEY", "").strip())


def load_config() -> AppConfig:
    """Load .env from the Code Agent repository and return validated settings."""

    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        load_dotenv(env_file, override=False)

    tasks_dir = Path(
        os.getenv("CODE_AGENT_TASKS_DIR", str(DEFAULT_TASKS_DIR))
    ).expanduser().resolve()

    base_url = os.getenv(
        "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
    ).strip().rstrip("/")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash").strip()
    log_level = os.getenv("CODE_AGENT_LOG_LEVEL", "INFO").strip().upper()

    try:
        timeout = float(os.getenv("DEEPSEEK_TIMEOUT", "120"))
    except ValueError as exc:
        raise ValueError("DEEPSEEK_TIMEOUT 必须是数字") from exc

    if not base_url:
        raise ValueError("DEEPSEEK_BASE_URL 不能为空")
    if not model:
        raise ValueError("DEEPSEEK_MODEL 不能为空")
    if timeout <= 0:
        raise ValueError("DEEPSEEK_TIMEOUT 必须大于 0")
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ValueError("CODE_AGENT_LOG_LEVEL 不是有效的日志级别")

    return AppConfig(
        project_root=PROJECT_ROOT,
        tasks_dir=tasks_dir,
        api_base_url=base_url,
        model=model,
        request_timeout_seconds=timeout,
        log_level=log_level,
    )


def require_api_key() -> None:
    """Fail early with a helpful message when a model command needs an API key."""

    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        raise RuntimeError(
            "尚未配置 DEEPSEEK_API_KEY。请在项目根目录的 .env 文件中配置，"
            "可参考 .env.example。"
        )
