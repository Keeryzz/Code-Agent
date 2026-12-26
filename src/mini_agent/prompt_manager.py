"""包内可信模板使用 $变量，插入的外部数据不会被二次解析。"""
from functools import lru_cache
from pathlib import Path
from string import Template


ROOT = Path(__file__).parent / "prompts"
TEMPLATES = frozenset({
    "baseline", "system", "planner", "plan", "replan", "task_step", "resume",
    "repair_start", "repair", "project", "readonly", "writable",
})


@lru_cache(maxsize=len(TEMPLATES))
def _template(name: str) -> Template:
    if name not in TEMPLATES:
        raise ValueError(f"未知提示词模板 {name}")
    path = ROOT / f"{name}.md"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"缺少可信提示词模板 {name}")
    return Template(path.read_text(encoding="utf8").strip())


def render(name: str, **fields) -> str:
    template = _template(name)
    try:
        return template.substitute(fields)
    except KeyError as exc:
        raise ValueError(f"{name}.md 缺少变量 {exc.args[0]}") from None
    except ValueError as exc:
        raise ValueError(f"{name}.md 含无效占位符，字面美元符号请写成 $$") from exc


def reference(text: str) -> str:
    """将不可信文本中的分隔标记转义，权限判断仍由程序执行。"""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
