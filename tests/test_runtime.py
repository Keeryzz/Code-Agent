import json
import tempfile
import unittest
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from mini_agent import tools
from mini_agent.agent import Agent
from mini_agent.runtime import LoopDetector, Run, Stopped, route, running
from mini_agent.task_storage import TaskStorage
from mini_agent.tool_registry import ToolRegistry
from mini_agent.tool_result import ToolResult
from mini_agent.web.app import create_app
from mini_agent.web.service import AgentService


def call(name, **args):
    return {"id": "id", "function": {"name": name, "arguments": json.dumps(args)}}


def response(tool=None):
    message = {"role": "assistant", "content": "完成"}
    if tool:
        message["tool_calls"] = [tool]
    return {"message": message, "finish_reason": "tool_calls" if tool else "stop"}


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for field, path in (("WORKSPACE_ROOT", self.root), ("BACKUP_ROOT", self.root / "backup")):
            p = patch.object(tools, field, path)
            p.start()
            self.addCleanup(p.stop)
        self.agent = Agent(task_storage=TaskStorage(self.root / "tasks"))
        self.registry = ToolRegistry()
        self.write = call("write_file", path="demo.py", content="private_text", overwrite=True)

    def test_exit_code_overrides_text(self):
        result = SimpleNamespace(returncode=1, stdout="执行状态：成功", stderr="")
        with patch("mini_agent.tools.subprocess.run", return_value=result):
            checks = self.agent._run_repair_checks()
        self.assertTrue(all(not c["passed"] for c in checks))

    def test_permissions(self):
        def names(write):
            return [d["function"]["name"] for d in self.registry.get_definitions(write)]
        self.assertNotIn("write_file", names(False))
        self.assertIn("write_file", names(True))
        self.assertNotIn("restore_file", names(True))
        with running(Run("chat", approve=lambda _: False, directory=self.root)):
            self.assertIn("restore_file", names(True))
            self.assertFalse(self.registry.execute_result(self.write, True).success)
        self.assertFalse((self.root/"demo.py").exists())

    def test_changed_during_approval(self):
        def change(preview):
            (self.root / "demo.py").write_text("original")
            return True
        with running(Run("chat", approve=change, directory=self.root)):
            self.assertFalse(self.registry.execute_result(self.write, True).success)
        self.assertEqual((self.root/"demo.py").read_text(), "original")

    def test_traces_and_restore(self):
        with running(Run("chat", approve=lambda _: True, directory=self.root)) as run:
            self.assertTrue(self.registry.execute_result(self.write, True).success)
            restore = call("restore_file", path="demo.py")
            self.assertTrue(self.registry.execute_result(restore, True).success)
        log = (self.root / (run.id + ".jsonl")).read_text()
        self.assertIn("restore_file", log)
        self.assertNotIn("private_text", log)
        self.assertNotIn("demo.py", log)
        self.assertFalse((self.root/"demo.py").exists())

    def test_loop(self):
        detector = LoopDetector()
        for i in range(3):
            warning = detector.observe(self.write, ToolResult(True))
        self.assertIn("重复", warning)
        self.assertFalse(detector.observe(self.write, ToolResult(False)))
        with patch("mini_agent.agent.call_llm", return_value=response(call("list_files"))) as model:
            with self.assertRaises(Stopped):
                self.agent.chat("查看项目")
            self.assertEqual(model.call_count, 5)

    def test_routes(self):
        self.assertEqual(route("修复测试失败"), "chat")
        self.assertEqual(route("修复测试失败", True), "repair")
        self.assertEqual(route("如何修复测试失败", True), "chat")
        self.assertEqual(route("重构代码"), "task")

    def test_verification_and_replan(self):
        plan = dict(goal="demo", steps=[dict(description="edit", expected_result="ok")])
        checks = [{"command": "test", "passed": False}]
        with (
            patch.object(self.agent.planner, "create_plan", return_value=plan),
            patch.object(self.agent.planner, "replan_task", return_value=plan) as replan,
            patch.object(self.agent, "_run_repair_checks", side_effect=[checks, [dict(command="test",passed=True)]]),
            patch("mini_agent.agent.call_llm", side_effect=[response(self.write), response()]*2),
            patch.object(self.agent, "build_code_context", return_value=""),
            patch.object(self.agent, "analyze_project", return_value={}),
        ):
            self.agent.plan_and_execute("change", allow_file_writes=True)
        replan.assert_called_once()
        step = self.agent.get_task_state()["steps"][-1]
        self.assertEqual(step["verification"]["status"], "passed")

    def wait_for(self, url, condition):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            job = self.client.get(url).json()
            if condition(job):
                return job
            sleep(0.01)
        self.fail(str(job))

    def web_write(self, action):
        service = AgentService(SimpleNamespace(tasks_dir=self.root / "tasks"), self.agent)
        self.client = TestClient(create_app(service))
        with (
            patch("mini_agent.web.service.require_api_key"),
            patch("mini_agent.web.jobs.Run", side_effect=lambda *args: Run(*args, directory=self.root)),
            patch("mini_agent.agent.call_llm", side_effect=[response(self.write), response()]),
        ):
            req = dict(message="edit", mode="chat", allow_file_writes=True)
            start = self.client.post("/api/jobs", json=req)
            self.assertEqual(start.status_code, 202)
            url = "/api/jobs/" + start.json()["id"]
            pending = self.wait_for(url, lambda j: j["approval"])
            self.assertIn("private_text", pending["approval"]["diff"])
            self.assertEqual(self.client.post("/api/jobs", json=req).status_code, 409)
            if action == "stop":
                self.client.post(url + "/stop")
            else:
                decision = dict(ticket=pending["approval"]["ticket"], allow=action == "allow")
                self.assertEqual(self.client.post(url + "/decision", json=decision).status_code, 200)
                self.assertEqual(self.client.post(url + "/decision", json=decision).status_code, 409)
            done = self.wait_for(url, lambda j: j["status"] != "running")
            self.assertEqual(done["status"], "stopped" if action == "stop" else "done")
            self.assertEqual((self.root/"demo.py").exists(), action == "allow")

    def test_web_approve(self):
        self.web_write("allow")

    def test_web_deny(self):
        self.web_write("deny")

    def test_web_stop(self):
        self.web_write("stop")

    def test_readonly_verification(self):
        from mini_agent.verifier import verify
        verdict, _ = verify(set(), set(), lambda: self.fail("只读步骤不应启动检查"))
        self.assertEqual(verdict, "unverified")

    def test_repair_denial_never_reports_success(self):
        with (
            patch("mini_agent.agent.call_llm", side_effect=[response(self.write), response()]),
            patch.object(self.agent, "_run_repair_checks") as checks,
            running(Run("repair", approve=lambda _: False, directory=self.root)),
        ):
            result = self.agent.repair_code("修改", allow_file_writes=True)
        checks.assert_not_called()
        self.assertIn("未成功", result)

    def test_cli_auto(self):
        from mini_agent.cli import main
        with (
            patch("mini_agent.cli.require_api_key"),
            patch("mini_agent.cli._create_agent") as create,
            patch("mini_agent.cli.Run", side_effect=lambda *args, **kw: Run(*args, directory=self.root, **kw)),
        ):
            self.assertEqual(main(["auto", "如何修复？"]), 0)
        create.return_value.chat.assert_called_once_with("如何修复？", allow_file_writes=False)
