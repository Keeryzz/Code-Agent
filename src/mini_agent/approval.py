"""审批内容仅在内存中传递，不进入轨迹。"""
from difflib import unified_diff
from mini_agent import tools
from mini_agent.runtime import current, checkpoint, emit


def preview(name, args):
    target = tools._resolve_workspace_path(args["path"])
    before = target.read_bytes() if target.exists() else None
    if name == "restore_file":
        backup = tools._find_latest_backup(target)
        if not backup:
            raise FileNotFoundError("找不到备份")
        metadata, info = backup
        after = metadata.with_suffix(".bak").read_bytes() if info["existed_before"] else None
    else:
        after = args["content"].encode("utf8")
    if max(len(before or b""), len(after or b"")) > tools.MAX_READ_BYTES:
        raise ValueError("文件过大，无法安全预览")
    path = target.relative_to(tools.WORKSPACE_ROOT).as_posix()
    diff = "".join(unified_diff(
        (before or b"").decode().splitlines(True), (after or b"").decode().splitlines(True),
        path if before is not None else "/dev/null", path if after is not None else "/dev/null"))
    action = "删除" if after is None else "新建" if before is None else "修改"
    return dict(tool=name, path=path, action=action, diff=diff), before, after


def confirm(name, args):
    run = current.get()
    if not run or not run.approve:
        if name == "restore_file":
            raise PermissionError("恢复操作需要单独确认")
        return
    request, before, after = preview(name, args)
    emit("approval", "waiting")
    allowed = run.approve(request)
    checkpoint()
    emit("approval", "approved" if allowed else "denied")
    if not allowed:
        raise PermissionError("用户拒绝了操作，不要重试此修改")
    if preview(name, args) != (request, before, after):
        raise PermissionError("审批期间文件或备份已变化，请重新确认")
