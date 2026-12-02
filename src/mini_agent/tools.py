
import os
import subprocess
import sys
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

SENSITIVE_FILENAMES = {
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

# 文件操作限制
MAX_READ_BYTES = 1_000_000
MAX_READ_CHARS = 20_000
MAX_WRITE_CHARS = 50_000
MAX_SEARCH_FILE_BYTES = 1_000_000
MAX_SEARCH_RESULTS = 50

# 命令输出限制
MAX_COMMAND_OUTPUT_CHARS = 12_000
COMMAND_TIMEOUT = 30


def _is_ignored_name(name: str) -> bool:
    """
    判断文件或目录是否应该被排除。
    """

    if name in IGNORED_NAMES:
        return True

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
    将相对路径解析成项目内的绝对路径。

    防止通过 ../ 或符号链接访问项目之外的位置。
    """

    if not isinstance(path, str) or not path.strip():
        raise ValueError("路径不能为空")

    requested_path = Path(path)

    if requested_path.is_absolute():
        raise ValueError("请使用相对于项目根目录的路径")

    if any(_is_ignored_name(part) for part in requested_path.parts):
        raise PermissionError("不允许访问该文件或目录")

    target_path = (WORKSPACE_ROOT / requested_path).resolve()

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
    读取项目中的 UTF-8 文本文件。
    """

    target_path = _resolve_workspace_path(path)

    if not target_path.exists():
        raise FileNotFoundError(f"文件不存在：{path}")

    if not target_path.is_file():
        raise ValueError(f"目标不是文件：{path}")

    if target_path.stat().st_size > MAX_READ_BYTES:
        raise ValueError("文件太大，暂不支持读取")

    try:
        content = target_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "当前只支持读取 UTF-8 文本文件"
        ) from exc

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
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("搜索内容不能为空")

    target_path = _resolve_workspace_path(path)

    if not target_path.is_dir():
        raise NotADirectoryError(f"目标不是目录：{path}")

    query = query.casefold()
    results = []

    for current_root, dirs, files in os.walk(target_path):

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


def run_command(command: str) -> str:
    """
    执行白名单中的开发检查命令。

    暂时不支持任意 Shell 命令。

    参数：
        command: 允许执行的命令字符串。

    返回：
        命令、退出码、标准输出和错误输出。
    """

    if not isinstance(command, str):
        raise TypeError("command 必须是字符串")

    command = command.strip()

    # 使用固定命令映射，禁止模型自行拼接任意命令
    allowed_commands = {
        "python -m compileall -q src": [
            sys.executable,
            "-m",
            "compileall",
            "-q",
            "src",
        ],

        "python -m unittest discover": [
            sys.executable,
            "-m",
            "unittest",
            "discover",
        ],

        "git status --short": [
            "git",
            "status",
            "--short",
        ],
    }

    command_args = allowed_commands.get(command)

    if command_args is None:
        raise PermissionError(
            "该命令不在允许列表中。"
            "当前只支持："
            + "；".join(allowed_commands.keys())
        )

    try:
        result = subprocess.run(
            command_args,
            cwd=WORKSPACE_ROOT,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT,
            shell=False,
            check=False,
        )

    except subprocess.TimeoutExpired:
        return (
            f"命令执行超时：{command}\n"
            f"最大执行时间：{COMMAND_TIMEOUT} 秒"
        )

    except FileNotFoundError as exc:
        return f"命令执行失败，找不到可执行程序：{exc}"

    stdout = result.stdout or ""
    stderr = result.stderr or ""

    # 控制返回给 LLM 的输出长度
    if len(stdout) > MAX_COMMAND_OUTPUT_CHARS:
        stdout = (
            stdout[:MAX_COMMAND_OUTPUT_CHARS]
            + "\n[标准输出过长，已截断]"
        )

    if len(stderr) > MAX_COMMAND_OUTPUT_CHARS:
        stderr = (
            stderr[:MAX_COMMAND_OUTPUT_CHARS]
            + "\n[错误输出过长，已截断]"
        )

    status = (
        "成功" if result.returncode == 0
        else "失败"
    )

    return (
        f"命令：{command}\n"
        f"执行状态：{status}\n"
        f"退出码：{result.returncode}\n\n"
        f"标准输出：\n{stdout or '（无输出）'}\n\n"
        f"错误输出：\n{stderr or '（无输出）'}"
    )
