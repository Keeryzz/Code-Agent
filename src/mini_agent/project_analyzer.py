
import ast
import os
from pathlib import Path
from typing import Any


DEFAULT_WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

# 不扫描虚拟环境、Git 数据、缓存和运行时数据
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".code_agent_backups",
    "data",
    "node_modules",
    "dist",
    "build",
    ".tox",
    ".nox",
}

SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "id_ed25519_github",
    "id_ecdsa",
    "id_dsa",
}

SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}


class _CallCollector(ast.NodeVisitor):
    """收集函数或方法内部调用的函数名称。"""

    def __init__(self):
        self.names: set[str] = set()

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func

        if isinstance(func, ast.Name):
            self.names.add(func.id)

        elif isinstance(func, ast.Attribute):
            self.names.add(func.attr)

        self.generic_visit(node)


class ProjectAnalyzer:
    """
    扫描项目文件，并通过 Python AST
    提取模块、类、函数和导入关系。
    """

    def __init__(
        self,
        root: str | Path | None = None,
        max_files: int = 1000,
        max_file_bytes: int = 1_000_000,
    ):

        self.root = Path(
            root or DEFAULT_WORKSPACE_ROOT
        ).expanduser().resolve()

        if not self.root.is_dir():
            raise NotADirectoryError(
                f"项目目录不存在：{self.root}"
            )

        if (
            isinstance(max_files, bool)
            or not isinstance(max_files, int)
            or max_files < 1
        ):
            raise ValueError("max_files 必须是正整数")

        if (
            isinstance(max_file_bytes, bool)
            or not isinstance(max_file_bytes, int)
            or max_file_bytes < 1
        ):
            raise ValueError(
                "max_file_bytes 必须是正整数"
            )

        self.max_files = max_files
        self.max_file_bytes = max_file_bytes

    @staticmethod
    def is_ignored_name(name: str) -> bool:
        """判断文件或目录是否应该被排除。"""

        if name in IGNORED_DIRS or name in SENSITIVE_NAMES:
            return True

        if name.startswith(".env.") and name != ".env.example":
            return True

        if Path(name).suffix.lower() in SENSITIVE_SUFFIXES:
            return True

        return False

    def _iter_project_files(self):
        """安全遍历项目文件，不跟随目录符号链接。"""

        count = 0

        for current, directories, filenames in os.walk(
            self.root,
            followlinks=False,
        ):

            current_path = Path(current)

            directories[:] = sorted(
                name
                for name in directories
                if not self.is_ignored_name(name)
                and not (current_path / name).is_symlink()
            )

            for filename in sorted(filenames):

                if self.is_ignored_name(filename):
                    continue

                path = current_path / filename

                if path.is_symlink() or not path.is_file():
                    continue

                try:
                    path.resolve().relative_to(self.root)

                except ValueError:
                    continue

                yield path

                count += 1

                if count >= self.max_files:
                    self._scan_truncated = True
                    return

        self._scan_truncated = False

    @staticmethod
    def _module_name(relative_path: str) -> str:
        """根据文件路径生成模块名称。"""

        parts = list(
            Path(relative_path).with_suffix("").parts
        )

        if parts and parts[-1] == "__init__":
            parts.pop()

        return ".".join(parts)

    def _analyze_python_file(
        self,
        path: Path,
    ) -> dict[str, Any]:
        """通过 AST 解析一个 Python 文件。"""

        relative = path.relative_to(self.root).as_posix()

        try:

            if path.stat().st_size > self.max_file_bytes:
                return {
                    "path": relative,
                    "module": self._module_name(relative),
                    "imports": [],
                    "classes": [],
                    "functions": [],
                    "error": (
                        f"文件超过分析大小限制 "
                        f"({self.max_file_bytes} bytes)"
                    ),
                }

            source = path.read_text(encoding="utf-8")

            tree = ast.parse(
                source,
                filename=relative,
            )

        except (
            OSError,
            UnicodeDecodeError,
            SyntaxError,
        ) as exc:

            return {
                "path": relative,
                "module": self._module_name(relative),
                "imports": [],
                "classes": [],
                "functions": [],
                "error": f"{type(exc).__name__}: {exc}",
            }

        imports = []
        classes = []
        functions = []

        # 提取项目中的导入关系
        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for item in node.names:
                    imports.append(item.name)

            elif isinstance(node, ast.ImportFrom):

                prefix = (
                    "." * node.level
                    + (node.module or "")
                )

                imported = [
                    item.name
                    for item in node.names
                ]

                imports.append({
                    "from": prefix,
                    "import": imported,
                })

        # 提取顶层类和函数
        for node in tree.body:

            if isinstance(node, ast.ClassDef):

                methods = []

                for child in node.body:

                    if isinstance(
                        child,
                        (ast.FunctionDef, ast.AsyncFunctionDef),
                    ):

                        methods.append({
                            "name": child.name,
                            "line": child.lineno,
                            "end_line": getattr(
                                child,
                                "end_lineno",
                                child.lineno,
                            ),
                        })

                classes.append({
                    "name": node.name,
                    "line": node.lineno,
                    "end_line": getattr(
                        node,
                        "end_lineno",
                        node.lineno,
                    ),
                    "methods": methods,
                })

            elif isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):

                collector = _CallCollector()
                collector.visit(node)

                functions.append({
                    "name": node.name,
                    "line": node.lineno,
                    "end_line": getattr(
                        node,
                        "end_lineno",
                        node.lineno,
                    ),
                    "calls": sorted(collector.names),
                })

        return {
            "path": relative,
            "module": self._module_name(relative),
            "imports": sorted(
                imports,
                key=lambda value: str(value).lower(),
            ),
            "classes": classes,
            "functions": functions,
            "error": None,
        }

    def analyze(self) -> dict[str, Any]:
        """
        分析整个项目。

        返回文件清单、Python 模块结构、类、
        函数、导入关系和解析错误。
        """

        files = []
        python_paths = []

        self._scan_truncated = False

        for path in self._iter_project_files():

            relative = path.relative_to(
                self.root
            ).as_posix()

            files.append(relative)

            if path.suffix.lower() == ".py":
                python_paths.append(path)

        modules = [
            self._analyze_python_file(path)
            for path in python_paths
        ]

        parse_errors = [
            {
                "path": item["path"],
                "error": item["error"],
            }
            for item in modules
            if item.get("error")
        ]

        return {
            "root": str(self.root),
            "total_files": len(files),
            "python_files": len(python_paths),
            "files": files,
            "modules": modules,
            "parse_errors": parse_errors,
            "truncated": self._scan_truncated,
        }
