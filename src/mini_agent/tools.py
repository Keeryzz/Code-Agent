
import os
from mini_agent.tool_result import ToolResult
import json
import uuid
import time
import difflib
import subprocess
import sys

from pathlib import Path


# Code Agent 的项目根目录
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

# 专门保存修改前的文件备份
BACKUP_ROOT = WORKSPACE_ROOT / ".code_agent_backups"

# 禁止访问的目录
IGNORED_NAMES = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ssh",
    ".code_agent_backups",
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
MAX_DIFF_CHARS = 20_000

# 命令执行限制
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
    将相对路径解析为项目内部的绝对路径。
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


def _create_backup(target_path: Path) -> str:
    """
    在文件修改之前创建备份。

    如果原文件不存在，也会记录原文件不存在的状态，
    方便后续恢复为创建文件之前的状态。
    """

    BACKUP_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    relative_path = target_path.relative_to(
        WORKSPACE_ROOT
    ).as_posix()

    backup_id = uuid.uuid4().hex

    existed_before = target_path.exists()

    if existed_before and not target_path.is_file():
        raise IsADirectoryError("备份目标必须是普通文件")

    # 如果文件存在，保存原始二进制内容
    if existed_before:

        backup_file = BACKUP_ROOT / f"{backup_id}.bak"

        backup_file.write_bytes(
            target_path.read_bytes()
        )

    # 保存备份信息
    metadata = {
        "backup_id": backup_id,
        "relative_path": relative_path,
        "existed_before": existed_before,
        "created_at": time.time_ns(),
    }

    metadata_file = BACKUP_ROOT / f"{backup_id}.json"

    metadata_file.write_text(
        json.dumps(metadata, ensure_ascii=False),
        encoding="utf-8",
    )

    return backup_id


def _find_latest_backup(target_path: Path):
    """
    查找指定文件最近一次修改之前的备份。
    """

    if not BACKUP_ROOT.is_dir():
        return None

    relative_path = target_path.relative_to(
        WORKSPACE_ROOT
    ).as_posix()

    latest_record = None
    latest_time = -1

    for metadata_file in BACKUP_ROOT.glob("*.json"):

        try:
            metadata = json.loads(
                metadata_file.read_text(encoding="utf-8")
            )

            if metadata.get("relative_path") != relative_path:
                continue

            created_at = metadata.get("created_at", 0)

            if not isinstance(created_at, int):
                continue

            if created_at > latest_time:

                latest_time = created_at

                latest_record = (
                    metadata_file,
                    metadata,
                )

        except (OSError, ValueError, TypeError):
            continue

    return latest_record


def list_files(path: str = ".") -> str:
    """
    列出项目目录中的文件和文件夹。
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

    result = [
        f"目录：{path}",
        "文件列表：",
    ]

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
        content = target_path.read_text(
            encoding="utf-8"
        )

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

    修改之前自动创建备份。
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
                "如需覆盖，请设置 overwrite=True"
            )

    # 1. 修改之前自动备份
    backup_id = _create_backup(target_path)

    # 2. 执行实际写入
    target_path.write_text(
        content,
        encoding="utf-8",
    )

    return (
        f"文件写入成功：{path}\n"
        f"备份编号：{backup_id}"
    )


def search_files(
    query: str,
    path: str = ".",
) -> str:
    """
    在项目文本文件中搜索关键词。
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
                name
                for name in dirs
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

                    for line_number, line in enumerate(
                        file,
                        start=1,
                    ):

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


def get_file_diff(path: str) -> str:
    """
    对比文件最近一次备份和当前版本之间的差异。
    """

    target_path = _resolve_workspace_path(path)

    if not target_path.exists() or not target_path.is_file():
        raise FileNotFoundError(f"文件不存在：{path}")

    latest_backup = _find_latest_backup(target_path)

    if latest_backup is None:
        return f"没有找到该文件的历史备份：{path}"

    metadata_file, metadata = latest_backup

    backup_id = metadata_file.stem

    if metadata.get("existed_before"):

        backup_file = BACKUP_ROOT / f"{backup_id}.bak"

        if not backup_file.is_file():
            raise FileNotFoundError("原始文件备份不存在")

        try:
            old_content = backup_file.read_text(
                encoding="utf-8"
            )

        except UnicodeDecodeError as exc:
            raise ValueError(
                "暂不支持对比非 UTF-8 文本文件"
            ) from exc

    else:
        # 这是一个新建文件，原始内容视为空
        old_content = ""

    new_content = target_path.read_text(
        encoding="utf-8"
    )

    relative_path = target_path.relative_to(
        WORKSPACE_ROOT
    ).as_posix()

    diff_lines = list(
        difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"before/{relative_path}",
            tofile=f"after/{relative_path}",
        )
    )

    if not diff_lines:
        return f"文件没有发生变化：{path}"

    diff = "".join(diff_lines)

    return (
        f"文件：{relative_path}\n"
        f"最近一次备份编号：{backup_id}\n\n"
        f"差异内容：\n{diff[:MAX_DIFF_CHARS]}"
    )


def restore_file(path: str) -> str:
    """
    恢复指定文件到最近一次修改之前的状态。
    """

    target_path = _resolve_workspace_path(path)

    latest_backup = _find_latest_backup(target_path)

    if latest_backup is None:
        raise FileNotFoundError(
            f"没有找到可以恢复的备份：{path}"
        )

    metadata_file, metadata = latest_backup

    backup_id = metadata_file.stem

    existed_before = metadata.get("existed_before")

    if not isinstance(existed_before, bool):
        raise ValueError("备份记录格式不正确")

    if existed_before:

        backup_file = BACKUP_ROOT / f"{backup_id}.bak"

        if not backup_file.is_file():
            raise FileNotFoundError("原始文件备份不存在")

        # 恢复原始二进制内容
        original_content = backup_file.read_bytes()

        target_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        target_path.write_bytes(original_content)

        return f"文件已恢复到修改前的版本：{path}"

    # 如果原文件在修改前不存在，
    # 说明这次操作是创建文件，恢复时应删除该文件。
    if target_path.exists():

        if not target_path.is_file():
            raise IsADirectoryError("恢复目标不是普通文件")

        target_path.unlink()

    return f"文件已恢复到创建前的状态：{path}"


def run_command(command: str) -> ToolResult:
    """
    执行白名单中的开发检查命令。
    """

    if not isinstance(command, str):
        raise TypeError("command 必须是字符串")

    command = command.strip()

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
        return ToolResult.failure(
            f"命令执行超时：{command}\n"
            f"最大执行时间：{COMMAND_TIMEOUT} 秒"
        )

    except FileNotFoundError as exc:
        return ToolResult.failure(f"命令执行失败：{exc}")

    stdout = result.stdout or ""
    stderr = result.stderr or ""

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

    output = f"标准输出：\n{stdout}\n错误输出：\n{stderr}"
    return ToolResult(
        success=result.returncode == 0,
        content=output,
        error=None if result.returncode == 0 else "命令执行失败",
        exit_code=result.returncode,
    )
