
import ast
import os
import re
from pathlib import Path
from typing import Any

from mini_agent.project_analyzer import (
    DEFAULT_WORKSPACE_ROOT,
    IGNORED_DIRS,
    SENSITIVE_NAMES,
    SENSITIVE_SUFFIXES,
)


SEARCHABLE_SUFFIXES = {
    ".py",
    ".md",
    ".rst",
    ".txt",
    ".toml",
    ".ini",
    ".cfg",
    ".yaml",
    ".yml",
    ".json",
    ".gitignore",
}


class CodeSearch:
    """在项目文本和 Python AST 中搜索代码、类、函数及方法。"""

    def __init__(
        self,
        root: str | Path | None = None,
        max_file_bytes: int = 1_000_000,
    ):

        self.root = Path(
            root or DEFAULT_WORKSPACE_ROOT
        ).expanduser().resolve()

        if not self.root.is_dir():
            raise NotADirectoryError(
                f"项目目录不存在：{self.root}"
            )

        self.max_file_bytes = max_file_bytes

    @staticmethod
    def _ignored(name: str) -> bool:

        if name in IGNORED_DIRS or name in SENSITIVE_NAMES:
            return True

        if name.startswith(".env.") and name != ".env.example":
            return True

        return Path(name).suffix.lower() in SENSITIVE_SUFFIXES

    def _resolve_scope(
        self,
        path: str | None,
    ) -> Path:
        """将搜索范围限制在项目根目录内部。"""

        if path is None or path in {"", "."}:
            return self.root

        requested = Path(path)

        if requested.is_absolute() or ".." in requested.parts:
            raise ValueError(
                "搜索路径必须是项目根目录内的相对路径"
            )

        if any(self._ignored(part) for part in requested.parts):
            raise PermissionError(
                "不允许搜索该目录或文件"
            )

        target = (self.root / requested).resolve()

        try:
            target.relative_to(self.root)

        except ValueError as exc:
            raise PermissionError(
                "不允许搜索项目工作区之外的位置"
            ) from exc

        if any(
            self._ignored(part)
            for part in target.relative_to(self.root).parts
        ):
            raise PermissionError(
                "不允许搜索该目录或文件"
            )

        return target

    def _iter_files(self, scope: Path):
        """遍历允许搜索的文本文件。"""

        if not scope.exists():
            raise FileNotFoundError(
                f"搜索路径不存在：{scope}"
            )

        if scope.is_file():

            if (
                self._ignored(scope.name)
                or scope.suffix.lower() not in SEARCHABLE_SUFFIXES
            ):
                return

            yield scope
            return

        if not scope.is_dir():
            raise NotADirectoryError(str(scope))

        for current, directories, filenames in os.walk(
            scope,
            followlinks=False,
        ):

            current_path = Path(current)

            directories[:] = sorted(
                name
                for name in directories
                if not self._ignored(name)
                and not (current_path / name).is_symlink()
            )

            for name in sorted(filenames):

                file_path = current_path / name

                if self._ignored(name) or file_path.is_symlink():
                    continue

                if file_path.suffix.lower() not in SEARCHABLE_SUFFIXES:
                    continue

                try:
                    file_path.resolve().relative_to(self.root)

                except ValueError:
                    continue

                yield file_path

    @staticmethod
    def _query_terms(query: str) -> list[str]:

        terms = re.findall(
            r"[A-Za-z_][A-Za-z0-9_]{1,}",
            query.lower(),
        )

        return list(dict.fromkeys(terms))[:12]

    def search(
        self,
        query: str,
        path: str | None = None,
        max_results: int = 20,
        context_lines: int = 2,
        *, automatic_context: bool = False,
    ) -> list[dict[str, Any]]:
        """
        根据关键词搜索文本文件。

        返回文件路径、行号、匹配内容和上下文片段。
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("搜索关键词不能为空")

        if len(query) > 200:
            raise ValueError(
                "搜索关键词不能超过 200 个字符"
            )

        if (
            isinstance(max_results, bool)
            or not isinstance(max_results, int)
            or not 1 <= max_results <= 100
        ):
            raise ValueError(
                "max_results 必须在 1 到 100 之间"
            )

        if (
            isinstance(context_lines, bool)
            or not isinstance(context_lines, int)
            or not 0 <= context_lines <= 5
        ):
            raise ValueError(
                "context_lines 必须在 0 到 5 之间"
            )

        scope = self._resolve_scope(path)

        terms = self._query_terms(query)
        query_lower = query.lower().strip()

        results = []

        for file_path in self._iter_files(scope):
            # 未选中的技能和模板不能因普通关键词命中而进入模型输入。
            if automatic_context and (
                file_path.name == "SKILL.md"
                or file_path.is_relative_to(self.root / "src/mini_agent/prompts")
            ):
                continue

            try:

                if file_path.stat().st_size > self.max_file_bytes:
                    continue

                lines = file_path.read_text(
                    encoding="utf-8"
                ).splitlines()

            except (OSError, UnicodeDecodeError):
                continue

            for index, line in enumerate(lines):

                lowered = line.lower()

                exact_match = query_lower in lowered

                matched_terms = [
                    term
                    for term in terms
                    if term in lowered
                ]

                if not exact_match and not matched_terms:
                    continue

                start = max(
                    0,
                    index - context_lines,
                )

                end = min(
                    len(lines),
                    index + context_lines + 1,
                )

                snippet = "\n".join(
                    f"{line_no + 1}: {lines[line_no]}"
                    for line_no in range(start, end)
                )

                results.append({
                    "path": file_path.relative_to(
                        self.root
                    ).as_posix(),
                    "line": index + 1,
                    "text": line.strip(),
                    "matched_terms": matched_terms,
                    "score": (
                        (10 if exact_match else 0)
                        + len(matched_terms)
                    ),
                    "snippet": snippet,
                })

        results.sort(
            key=lambda item: (
                -item["score"],
                item["path"].lower(),
                item["line"],
            )
        )

        return results[:max_results]

    def search_symbols(
        self,
        name: str,
        path: str | None = None,
        max_results: int = 20,
    ) -> list[dict[str, Any]]:
        """
        使用 AST 搜索类、函数和方法定义。
        """

        if not isinstance(name, str) or not name.strip():
            raise ValueError("符号名称不能为空")

        if len(name) > 100:
            raise ValueError(
                "符号名称不能超过 100 个字符"
            )

        if (
            isinstance(max_results, bool)
            or not isinstance(max_results, int)
            or not 1 <= max_results <= 100
        ):
            raise ValueError(
                "max_results 必须在 1 到 100 之间"
            )

        scope = self._resolve_scope(path)
        needle = name.casefold()

        results = []

        for file_path in self._iter_files(scope):

            if file_path.suffix.lower() != ".py":
                continue

            try:

                if file_path.stat().st_size > self.max_file_bytes:
                    continue

                source = file_path.read_text(
                    encoding="utf-8"
                )

                tree = ast.parse(
                    source,
                    filename=str(file_path),
                )

                lines = source.splitlines()

            except (OSError, UnicodeDecodeError, SyntaxError):
                continue

            nodes = []

            for node in ast.walk(tree):

                if isinstance(node, ast.ClassDef):
                    nodes.append(("class", node))

                elif isinstance(
                    node,
                    (ast.FunctionDef, ast.AsyncFunctionDef),
                ):
                    nodes.append(("function", node))

            for kind, node in nodes:

                if needle not in node.name.casefold():
                    continue

                start = node.lineno

                end = getattr(
                    node,
                    "end_lineno",
                    start,
                )

                snippet_end = min(
                    end,
                    start + 79,
                )

                snippet = "\n".join(
                    f"{line_no}: {lines[line_no - 1]}"
                    for line_no in range(
                        start,
                        snippet_end + 1,
                    )
                )

                results.append({
                    "kind": kind,
                    "name": node.name,
                    "path": file_path.relative_to(
                        self.root
                    ).as_posix(),
                    "line": start,
                    "end_line": end,
                    "snippet": snippet,
                })

        results.sort(
            key=lambda item: (
                item["path"].lower(),
                item["line"],
            )
        )

        return results[:max_results]
