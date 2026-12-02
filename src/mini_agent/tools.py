
import os
from pathlib import Path


# Code Agent 的工作目录：项目根目录
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

# 禁止访问的目录
IGNORED_NAMES = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ssh",
}

# 常见私钥文件名称
SENSITIVE_FILENAMES = {
    "id_rsa",
    "id_ed25519",
    "id_ed25519_github",
    "id_ecdsa",
    "id_dsa",
}

# 敏感文件后缀
SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

# 文件操作限制
MAX_READ_BYTES = 1_000_000
MAX_READ_CHARS = 20_000
MAX_WRITE_CHARS = 50_000
MAX_SEARCH_FILE_BYTES = 1_000_000
MAX_SEARCH_RESULTS = 50


def _is_ignored_name(name: str) -> bool:
    """
    判断文件或目录是否应该被排除。
    """

    if name in IGNORED_NAMES:
        return True

    # 禁止访问真实环境配置，但允许安全的示例文件
    if name == ".env":
        return True

    if name.startswith(".env.") and name != ".env.example":
        return True

    if name in SENSITIVE_FILENAMES:
        return True

    if Path(name).suffix.lower() in SENSITIVE_SUFFIXES:
        return True

    return False


def _resolve_workspace_path(path: str) -> Path:
    """
    将用户提供的相对路径解析为项目内的绝对路径。

    防止通过 ../ 或符号链接访问项目之外的位置。
    """

    if not isinstance(path, str) or not path.strip():
        raise ValueError("路径不能为空")

    requested_path = Path(path)

    if requested_path.is_absolute():
        raise ValueError("请使用相对于项目根目录的路径")

    # 禁止路径中出现敏感文件或目录
    if any(_is_ignored_name(part) for part in requested_path.parts):
        raise PermissionError("不允许访问该文件或目录")

    target_path = (WORKSPACE_ROOT / requested_path).resolve()

    # 检查解析后的路径是否仍然位于项目根目录内
    try:
        relative_path = target_path.relative_to(WORKSPACE_ROOT)
    except ValueError:
        raise PermissionError(
            "不允许访问项目工作目录之外的位置"
        )

    if any(_is_ignored_name(part) for part in relative_path.parts):
        raise PermissionError("不允许访问该文件或目录")

    return target_path


def list_files(path: str = ".") -> str:
    """
    列出项目工作目录中的文件和文件夹。
    """

    target_path = _resolve_workspace_path(path)

    if not target_path.exists():
        raise FileNotFoundError(f"目录不存在：{path}")

    if not target_path.is_dir():
        raise NotADirectoryError(f"目标不是目录：{path}")

    entries = []

    for item in target_path.iterdir():

        if _is_ignored_name(item.name):
            continue

        # 检查符号链接是否指向工作区之外
        try:
            _resolve_workspace_path(
                str(item.relative_to(WORKSPACE_ROOT))
            )
        except (ValueError, PermissionError):
            continue

        entries.append(item)

    entries = sorted(
        entries,
        key=lambda item: (
            not item.is_dir(),
            item.name.lower(),
        ),
    )

    if not entries:
        return f"目录 {path} 为空"

    entries = entries[:100]

    result = [f"目录：{path}", "文件列表："]

    for item in entries:
        name = item.name + "/" if item.is_dir() else item.name
        result.append(f"- {name}")

    return "\n".join(result)


def read_file(path: str) -> str:
    """
    读取项目中的文本文件。

    参数：
        path: 相对于项目根目录的文件路径

    返回：
        文件文本内容
    """

    target_path = _resolve_workspace_path(path)

    if not target_path.exists():
        raise FileNotFoundError(f"文件不存在：{path}")

    if not target_path.is_file():
        raise ValueError(f"目标不是文件：{path}")

    # 限制读取文件大小
    if target_path.stat().st_size > MAX_READ_BYTES:
        raise ValueError("文件太大，暂不支持读取")

    try:
        content = target_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("当前只支持读取 UTF-8 文本文件") from exc

    # 限制返回给模型的文本长度
    if len(content) > MAX_READ_CHARS:
        content = (
            content[:MAX_READ_CHARS]
            + "\n\n[文件内容过长，已截断]"
        )

    return content


def write_file(
    path: str,
    content: str,
    overwrite: bool = False,
) -> str:
    """
    创建或修改项目中的文本文件。

    默认不覆盖已有文件。
    """

    if not isinstance(content, str):
        raise TypeError("content 必须是字符串")

    if len(content) > MAX_WRITE_CHARS:
        raise ValueError("写入内容过长")

    if not isinstance(overwrite, bool):
        raise TypeError("overwrite 必须是布尔值")

    target_path = _resolve_workspace_path(path)

    # 暂时要求父目录已经存在
    if not target_path.parent.is_dir():
        raise FileNotFoundError(
            f"目标目录不存在：{target_path.parent}"
        )

    if target_path.exists():

        if target_path.is_dir():
            raise IsADirectoryError("不能将文件写入目录")

        if not overwrite:
            raise FileExistsError(
                f"文件已经存在：{path}。"
                "如需覆盖，请明确设置 overwrite=true"
            )

    target_path.write_text(
        content,
        encoding="utf-8",
    )

    return f"文件写入成功：{path}"


def search_files(
    query: str,
    path: str = ".",
) -> str:
    """
    在项目文本文件中搜索指定内容。

    参数：
        query: 搜索关键词
        path: 搜索起始目录

    返回：
        文件路径、行号和匹配内容
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("搜索内容不能为空")

    target_path = _resolve_workspace_path(path)

    if not target_path.is_dir():
        raise NotADirectoryError(f"目标不是目录：{path}")

    query = query.casefold()

    results = []

    # os.walk 可以在遍历过程中排除不需要搜索的目录
    for current_root, dirs, files in os.walk(target_path):

        # 过滤敏感目录，避免遍历虚拟环境和密钥目录
        dirs[:] = sorted(
            [
                name for name in dirs
                if not _is_ignored_name(name)
            ]
        )

        for filename in sorted(files):

            if _is_ignored_name(filename):
                continue

            file_path = Path(current_root) / filename

            try:
                safe_path = _resolve_workspace_path(
                    str(file_path.relative_to(WORKSPACE_ROOT))
                )

                if not safe_path.is_file():
                    continue

                if safe_path.stat().st_size > MAX_SEARCH_FILE_BYTES:
                    continue

                with safe_path.open(
                    "r",
                    encoding="utf-8",
                ) as file:

                    for line_number, line in enumerate(file, start=1):

                        if query in line.casefold():

                            snippet = line.strip()[:300]

                            results.append(
                                f"{safe_path.relative_to(WORKSPACE_ROOT)}:"
                                f"{line_number}: {snippet}"
                            )

                            if len(results) >= MAX_SEARCH_RESULTS:
                                break

            except (
                OSError,
                UnicodeDecodeError,
                ValueError,
                PermissionError,
            ):
                # 无法读取的文件跳过，不影响其他文件
                continue

            if len(results) >= MAX_SEARCH_RESULTS:
                break

        if len(results) >= MAX_SEARCH_RESULTS:
            break

    if not results:
        return f"没有找到包含 '{query}' 的内容"

    output = "\n".join(results)

    if len(results) >= MAX_SEARCH_RESULTS:
        output += "\n[结果达到上限，更多内容已省略]"

    return output
