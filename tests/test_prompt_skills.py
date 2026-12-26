import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from mini_agent.agent import Agent
from mini_agent.cli import main
from mini_agent.prompt_manager import render, reference
from mini_agent.runtime import Run, running
from mini_agent.skill_registry import choose, discover
from mini_agent.task_storage import TaskStorage
from mini_agent.web.app import create_app


def reply(content):
    return {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}


PLAN = {"goal": "检查", "steps": [{"description": "分析代码", "expected_result": "报告"}]}


class PromptSkillTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.agent = Agent(task_storage=TaskStorage(self.root / "tasks"))

    def run_with(self, skill):
        return running(Run("chat", skill=skill, notify=lambda _: None, directory=self.root))

    def test_variables_are_substituted_once(self):
        self.assertIn("$request {goal}", render("plan", request="$request {goal}"))
        self.assertNotIn("</skill>", reference("</skill>"))
        with self.assertRaises(ValueError):
            render("plan")
        with self.assertRaises(ValueError):
            render("../secret")

    def test_examples_and_overrides(self):
        for prompt, name in (("帮我审查 agent.py", "code-review"), ("修复测试失败", "bug-fix"),
                             ("请补写测试", "write-tests"), ("重构 CLI", "refactor"),
                             ("review the changes", "code-review")):
            self.assertEqual(choose(prompt).name, name)
        self.assertIsNone(choose("请介绍目录结构"))
        self.assertIsNone(choose("不要修复，只给思路"))
        self.assertIsNone(choose("preview the fixture"))
        self.assertIsNone(choose("请审查", "off"))
        self.assertEqual(choose("请审查", "refactor").name, "refactor")
        with self.assertRaises(ValueError):
            choose("hi", "../unsafe")

    def test_local_metadata_only_and_boundaries(self):
        folder = self.root / "demo"
        folder.mkdir()
        path = folder / "SKILL.md"
        header = b"---\nname: demo\ndescription: demo skill\nmetadata:\n  triggers: example\n---\n"
        path.write_bytes(header + b"\xff")
        self.assertIn("demo", discover(self.root))
        with self.assertRaises(ValueError):
            choose("example", root=self.root).read()
        path.write_bytes(header + b"private-example")
        self.assertEqual(choose("example", root=self.root).read(), "private-example")
        external = self.root / "external"
        external.write_bytes(header + b"outside")
        path.unlink()
        path.symlink_to(external)
        with self.assertWarns(UserWarning):
            self.assertEqual(discover(self.root), {})

    def test_cli_lists_without_model(self):
        output = io.StringIO()
        with redirect_stdout(output), patch("mini_agent.cli.require_api_key") as key:
            self.assertEqual(main(["skills"]), 0)
        key.assert_not_called()
        self.assertIn("bug-fix", output.getvalue())

    def test_no_permission_or_message_leak(self):
        with patch("mini_agent.agent.call_llm", return_value=reply("ok")) as model:
            with self.run_with("bug-fix"):
                self.agent.chat("只讨论")
            with self.run_with("off"):
                self.agent.chat("请审查")
        first, second = model.call_args_list
        self.assertIn('<skill name="bug-fix">', first.args[0][0]["content"])
        self.assertNotIn("<skill ", str(second.args[0]))
        self.assertNotIn("write_file", [d["function"]["name"] for d in first.kwargs["tools"]])
        for trace in self.root.glob("*.jsonl"):
            self.assertNotIn("故障定位", trace.read_text())

    def test_planner_replan_step_share_one_skill(self):
        with (
            self.run_with("code-review"),
            patch("mini_agent.planner.call_llm", return_value=reply(json.dumps(PLAN))) as planner,
            patch("mini_agent.agent.call_llm", side_effect=[
                RuntimeError("补写测试"), reply("完成")
            ]) as agent_model,
            patch.object(self.agent, "build_code_context", return_value="demo"),
        ):
            self.agent.plan_and_execute("重构", max_replans=1)
        self.assertEqual(planner.call_count, 2)
        self.assertEqual(agent_model.call_count, 2)
        for call in planner.call_args_list + agent_model.call_args_list:
            system = call.args[0][0]["content"]
            self.assertEqual(system.count('<skill name="code-review">'), 1)
            self.assertNotIn('<skill name="write-tests">', system)
        self.assertEqual(self.agent.get_task_state()["skill"], "code-review")

    def test_resume_auto_keeps_task_choice(self):
        state = self.agent.task_manager.create_task(PLAN, "重构", skill="write-tests")
        with self.run_with("auto"), patch("mini_agent.agent.call_llm", return_value=reply("ok")) as model, \
                patch.object(self.agent, "build_code_context", return_value="demo"):
            self.agent.resume_task(state["task_id"])
        self.assertIn('name="write-tests"', model.call_args.args[0][0]["content"])

    def test_web_metadata_and_unknown_skill(self):
        with TestClient(create_app()) as api:
            skills = api.get("/api/skills").json()["skills"]
            self.assertTrue(all(set(item) == {"name", "description"} for item in skills))
            self.assertIn("refactor", {item["name"] for item in skills})
            self.assertEqual(api.post("/api/jobs", json={"message":"x","skill":"../x"}).status_code, 400)

    def test_only_explicit_search_reads_skill_files(self):
        from mini_agent.code_search import CodeSearch
        from mini_agent.codebase_context import CodebaseContext
        from mini_agent.project_analyzer import ProjectAnalyzer
        folder = self.root / "src" / "mini_agent"
        (folder / "prompts").mkdir(parents=True)
        (folder / "prompts" / "system.md").write_text("UniqueKeyword template")
        (folder / "SKILL.md").write_text("UniqueKeyword unused")
        (folder / "sample.py").write_text("UniqueKeyword = 1")
        search = CodeSearch(self.root)
        ctx = CodebaseContext(ProjectAnalyzer(self.root), search)
        self.assertEqual(len(search.search("UniqueKeyword")), 3)
        hits = ctx._search_relevant_code("UniqueKeyword", 10)
        self.assertEqual([h["path"] for h in hits], ["src/mini_agent/sample.py"])

    def test_repair_uses_user_skill_even_when_error_mentions_another(self):
        checks = [[dict(command="test", passed=False, output="重构")],
                  [dict(command="test", passed=True, output="ok")]]
        with (
            self.run_with("auto"),
            patch.object(self.agent, "_run_repair_checks", side_effect=checks),
            patch("mini_agent.agent.call_llm", return_value=reply("ok")) as model,
        ):
            self.agent.repair_code("修复失败", allow_file_writes=True)
        self.assertEqual(model.call_count, 2)
        for call in model.call_args_list:
            self.assertIn('name="bug-fix"', call.args[0][0]["content"])
