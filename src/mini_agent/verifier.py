"""按实际写入和工具结果判断步骤，检查通过仅代表自动检查覆盖的范围。"""


def verify(changes, failures, run_checks):
    if failures:
        return "failed", "以下工具未成功：" + "、".join(sorted(failures))
    if not changes:
        return "unverified", "无可自动验证的文件修改，请人工确认结果"
    if not any(path.endswith(".py") for path in changes):
        return "unverified", "文件操作成功，内容需人工确认"
    checks = run_checks()
    failed = [c["command"] for c in checks if not c["passed"]]
    if failed:
        return "failed", "未通过：" + "、".join(failed)
    if not checks:
        return "unverified", "没有可用检查"
    return "passed", "编译及单元测试通过，功能验收仍需确认"
