
"""安装包必须包含 Web 前端静态资源。"""

import unittest
from importlib.resources import files


class TestWebPackageResources(unittest.TestCase):
    def test_static_assets_are_available_as_package_resources(self):
        static_dir = files("mini_agent.web").joinpath("static")

        for filename in ("index.html", "styles.css", "app.js"):
            with self.subTest(filename=filename):
                resource = static_dir.joinpath(filename)
                self.assertTrue(resource.is_file(), f"缺少静态资源：{filename}")
                self.assertGreater(
                    len(resource.read_bytes()),
                    0,
                    f"静态资源为空：{filename}",
                )


if __name__ == "__main__":
    unittest.main()
