
from pathlib import Path


# Code Agent 的工作目录：项目根目录
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

# 不允许工具向模型暴露这些目录和文件
IGNORED_NAMES = {
    ".git",
    ".venv",
    "__pycache__",
    ".env",
}


def list_files(path: str = ".") -> str:
    """
    列出工作目录中的文件和文件夹。

    参数：
        path: 相对于项目根目录的路径

    返回：
        文件和文件夹列表
    """

    if not isinstance(path, str):
        raise TypeError("path 必须是字符串")

    # 将目标路径转换为绝对路径
    target_path = (WORKSPACE_ROOT / path).resolve()

    # 检查目标是否位于项目根目录内
    try:
        target_path.relative_to(WORKSPACE_ROOT)
    except ValueError:
        raise ValueError("不允许访问项目工作目录之外的位置")

    if not target_path.exists():
        raise FileNotFoundError(f"目录不存在：{path}")

    if not target_path.is_dir():
        raise NotADirectoryError(f"目标不是目录：{path}")

    entries = sorted(
        [
            item
            for item in target_path.iterdir()
            if item.name not in IGNORED_NAMES
        ],
        key=lambda item: (
            not item.is_dir(),
            item.name.lower(),
        ),
    )

    if not entries:
        return f"目录 {path} 为空"

    # 最多返回 100 个项目
    entries = entries[:100]

    result = [f"目录：{path}", "文件列表："]

    for item in entries:
        name = item.name + "/" if item.is_dir() else item.name
        result.append(f"- {name}")

    return "\n".join(result)
