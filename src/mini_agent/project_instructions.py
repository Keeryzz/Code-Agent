"""Load and safely present project-local AGENTS.md instructions."""

import os
from pathlib import Path


MAX_INSTRUCTION_FILES = 20
MAX_INSTRUCTION_FILE_BYTES = 20_000
MAX_TOTAL_INSTRUCTION_CHARS = 30_000

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".code_agent_backups",
    "node_modules",
    "venv",
}


class ProjectInstructions:
    """Discover and load AGENTS.md files inside one project root.

    The returned text is project-provided guidance, not a security policy.
    Callers must keep system-level safety rules and user authorization in force.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()

        if not self.root.exists() or not self.root.is_dir():
            raise ValueError("项目指令根目录必须是存在的目录")

    def discover(self) -> list[Path]:
        """Find AGENTS.md files deterministically, without following symlinks."""

        discovered: list[Path] = []

        for current_root, dirs, files in os.walk(
            self.root,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current_root)
            dirs[:] = sorted(
                name
                for name in dirs
                if name not in IGNORED_DIRECTORIES
                and not (current_path / name).is_symlink()
            )

            if "AGENTS.md" in files:
                candidate = current_path / "AGENTS.md"
                if candidate.is_file() and not candidate.is_symlink():
                    discovered.append(candidate)

            if len(discovered) >= MAX_INSTRUCTION_FILES:
                break

        return sorted(
            discovered,
            key=lambda path: path.relative_to(self.root).as_posix(),
        )

    def load(self) -> str:
        """Read discovered instruction files with per-file and total limits."""

        files = self.discover()
        if not files:
            return "未发现 AGENTS.md，当前项目没有额外的项目级指令。"

        sections: list[str] = []
        total_chars = 0

        for path in files:
            relative_path = path.relative_to(self.root).as_posix()

            try:
                if path.stat().st_size > MAX_INSTRUCTION_FILE_BYTES:
                    content = (
                        f"[文件超过 {MAX_INSTRUCTION_FILE_BYTES} 字节，未读取]"
                    )
                else:
                    content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                content = f"[读取失败：{type(exc).__name__}: {exc}]"

            section = f"### {relative_path}\n{content.strip()}"
            remaining = MAX_TOTAL_INSTRUCTION_CHARS - total_chars

            if remaining <= 0:
                break

            if len(section) > remaining:
                section = section[:remaining] + "\n[项目指令总长度达到上限，后续内容已省略]"

            sections.append(section)
            total_chars += len(section)

            if total_chars >= MAX_TOTAL_INSTRUCTION_CHARS:
                break

        return "\n\n".join(sections)
