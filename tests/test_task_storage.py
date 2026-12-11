
import tempfile
import unittest

from mini_agent.task_storage import TaskStorage


class TestTaskStorage(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = TaskStorage(self.temp_dir.name)
        self.task = {
            "task_id": "a" * 32,
            "status": "completed",
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_delete_removes_task_file(self):
        self.storage.save(self.task)

        self.storage.delete(self.task["task_id"])

        with self.assertRaises(FileNotFoundError):
            self.storage.load(self.task["task_id"])

    def test_delete_rejects_invalid_id(self):
        with self.assertRaises(ValueError):
            self.storage.delete("../outside")


if __name__ == "__main__":
    unittest.main()
