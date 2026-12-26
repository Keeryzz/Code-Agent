from dataclasses import asdict, dataclass
import json


@dataclass(frozen=True)
class ToolResult:
    success: bool
    content: str = ""
    error: str | None = None
    exit_code: int | None = None

    @classmethod
    def failure(cls, message):
        return cls(False, error=message)

    def for_model(self, warning="", progress=None):
        data = asdict(self)
        if progress:
            data["agent_status"] = progress
        if warning:
            data["warning"] = warning
        return json.dumps(data, ensure_ascii=False)
