"""Command-line interface for the Code Agent."""

from mini_agent.runtime import Run, running, route
from mini_agent.skill_registry import discover
import argparse
import json
import sys
from typing import Sequence

from mini_agent.config import load_config, require_api_key


VERSION = "0.2.0"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-agent",
        description="本地 Code Agent：分析项目、执行开发任务并管理历史任务。",
    )
    parser.add_argument(
        "--version", action="version", version=f"code-agent {VERSION}"
    )

    subparsers = parser.add_subparsers(dest="command")

    chat_parser = subparsers.add_parser("chat", help="进入交互式对话")
    chat_parser.add_argument(
        "--allow-file-writes",
        action="store_true",
        help="允许本次交互调用写文件工具（默认禁止）",
    )

    analyze_parser = subparsers.add_parser("analyze", help="分析当前项目结构")
    analyze_parser.add_argument(
        "--json", action="store_true", help="以 JSON 格式输出完整分析结果"
    )

    run_parser = subparsers.add_parser("run", help="规划并执行一个开发任务")
    run_parser.add_argument("task", help="要交给 Agent 的开发任务")
    run_parser.add_argument(
        "--allow-file-writes",
        action="store_true",
        help="授权本次任务修改项目文件（默认禁止）",
    )
    run_parser.add_argument(
        "--max-replans", type=int, default=2,
        help="任务失败后最多重新规划次数（默认 2）",
    )

    tasks_parser = subparsers.add_parser("tasks", help="列出已保存的任务")
    tasks_parser.add_argument(
        "--json", action="store_true", help="以 JSON 格式输出"
    )

    resume_parser = subparsers.add_parser("resume", help="恢复一个历史任务")
    resume_parser.add_argument("task_id", help="任务 ID")
    resume_parser.add_argument(
        "--allow-file-writes",
        action="store_true",
        help="授权恢复后的任务修改项目文件（默认禁止）",
    )
    resume_parser.add_argument(
        "--max-replans", type=int, default=2,
        help="最多重新规划次数（默认 2）",
    )

    repair_parser = subparsers.add_parser("repair", help="执行代码修改和自动检查修复")
    repair_parser.add_argument("task", help="要修复或实现的代码任务")
    repair_parser.add_argument(
        "--allow-file-writes", action="store_true",
        help="授权 Agent 修改项目文件（默认禁止）",
    )
    repair_parser.add_argument(
        "--max-attempts", type=int, default=3,
        help="自动修复轮数（默认 3）",
    )

    auto = subparsers.add_parser("auto", help="自动选择对话、规划或修复")
    auto.add_argument("task")
    auto.add_argument("--allow-file-writes", action="store_true")
    subparsers.add_parser("skills", help="列出可用技能及说明")
    for command in (chat_parser, run_parser, repair_parser, resume_parser, auto):
        command.add_argument("--skill", default="auto", metavar="NAME",
                             help="auto 自动选择，off 关闭，或指定技能名称")
    experiment = subparsers.add_parser("eval", help="运行 A/B/C 提示词对照评测")
    experiment.add_argument("--live", action="store_true", help="真实调用模型，可能产生费用")
    experiment.add_argument("--repeat", type=int, choices=range(1, 6), default=1)
    return parser


def _create_agent(config):
    """Import Agent only after .env has been loaded."""

    from mini_agent.agent import Agent
    from mini_agent.task_storage import TaskStorage

    return Agent(task_storage=TaskStorage(config.tasks_dir))


def _print_tasks(tasks: list[dict], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(tasks, ensure_ascii=False, indent=2))
        return

    if not tasks:
        print("当前没有保存的任务。")
        return

    for task in tasks:
        print(
            f"{task.get('task_id', '')}  "
            f"[{task.get('status', 'unknown')}]  "
            f"{task.get('goal', '')}  "
            f"({task.get('completed_steps', 0)}/"
            f"{task.get('total_steps', 0)} 步)"
        )


def approve(change):
    print(f"{change['action']} {change['path']!r} ({change['tool']})")
    print(change["diff"].replace(chr(27), "␛"))
    try:
        return input("仅批准本次操作？[y/N] ").strip().lower() == "y"
    except EOFError:
        return False


def _run_command(args):
    if args.command == "eval":
        load_config()
        from mini_agent.evaluation import evaluate, REPORTS
        print("真实评测（可能产生费用）" if args.live else "离线预演 · 无模型评分")
        result = evaluate(args.live, args.repeat)
        for row in result["summary"]:
            display = {k: "—" if v is None else v for k,v in row.items()}
            score = f"{row['passed']}/{row['count']}" if args.live else "—"
            rate = f"{row['rate']:.1%}" if row["rate"] is not None else "—"
            print(f"{row['variant']} {row['title']}  通过 {score}  估算输入 {row['estimated']}  "
                  f"实际输入/输出 {display['input']}/{display['output']}  缓存 {rate}  "
                  f"工具 {row['tools']}  耗时(ms) {display['ms']}  异常 {row['errors']}")
        print("报告", REPORTS / (result["id"] + ".json"))
        return int(any(r["errors"] for r in result["summary"]))
    if args.command == "skills":
        for skill in discover().values():
            print(f"{skill.name:16} {skill.description}")
        return 0
    if args.command in {"tasks", "analyze"}:
        return _dispatch(args)
    mode = route(args.task, args.allow_file_writes) if args.command == "auto" else args.command
    if args.skill not in {"auto", "off"} and args.skill not in discover():
        raise ValueError("技能不存在，运行 code-agent skills 查看可用名称")
    with running(Run(mode, approve=approve, skill=args.skill)) as run:
        print(f"[{mode}] 轨迹 {run.id}", file=sys.stderr)
        return _dispatch(args, mode)


def _dispatch(args, mode=None):
    # 加载配置必须发生在 Agent/LLM 模块导入之前。
    config = load_config()

    if args.command in {"chat", "run", "resume", "repair", "auto"}:
        require_api_key()
        agent = _create_agent(config)

    if args.command == "analyze":
        agent = _create_agent(config)
        result = agent.analyze_project()
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"项目根目录：{config.project_root}")
            print(f"分析结果：{result}")
        return 0

    if args.command == "tasks":
        agent = _create_agent(config)
        _print_tasks(agent.list_tasks(), args.json)
        return 0

    if args.command == "auto":
        handler = {"chat": agent.chat, "task": agent.plan_and_execute, "repair": agent.repair_code}[mode]
        print(handler(args.task, allow_file_writes=args.allow_file_writes))
        return 0

    if args.command == "chat":
        print("已进入 Code Agent 对话。输入 exit 或 quit 结束。")
        if args.allow_file_writes:
            print("注意：本次交互已允许 Agent 使用文件写入工具。")
        while True:
            try:
                user_input = input("\n你：").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n已退出对话。")
                return 0
            if user_input.lower() in {"exit", "quit"}:
                print("已退出对话。")
                return 0
            if user_input == "/compact":
                count = agent.compact()
                print(f"已整理 {count} 轮历史，下一轮生效。" if count else "暂时无需压缩。")
                continue
            if not user_input:
                continue
            try:
                response = agent.chat(
                    user_input,
                    allow_file_writes=args.allow_file_writes,
                )
                print(f"\nAgent：{response}")
            except Exception as exc:
                print(f"\n本轮执行失败：{exc}", file=sys.stderr)

    if args.command == "run":
        result = agent.plan_and_execute(
            args.task,
            allow_file_writes=args.allow_file_writes,
            max_replans=args.max_replans,
        )
        print(result)
        return 0

    if args.command == "resume":
        result = agent.resume_task(
            args.task_id,
            allow_file_writes=args.allow_file_writes,
            max_replans=args.max_replans,
        )
        print(result)
        return 0

    if args.command == "repair":
        result = agent.repair_code(
            args.task,
            allow_file_writes=args.allow_file_writes,
            max_repair_attempts=args.max_attempts,
        )
        print(result)
        return 0

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    try:
        return _run_command(args)
    except (ValueError, RuntimeError, PermissionError, FileNotFoundError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
