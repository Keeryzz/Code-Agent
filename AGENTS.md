# Code-Agent 开发指南

这个项目用 Python 直接实现 Coding Agent，方便跟踪每轮模型输入、工具调用和执行结果。修改时保留可单独测试的模块边界，避免无关重构。

## 定位代码

- 源码在 src/mini_agent，修改源码，不编辑 build 或 egg-info 中的构建产物。
- cli.py 和 web/service.py 是入口。通用行为优先放在共享模块，并检查两个入口的表现。
- agent.py 组织对话和任务执行，llm.py 负责模型请求与网络重试。执行步骤时项目规范由系统消息统一注入，避免在步骤提示词中重复拼接。
- planner.py 生成或修订计划，task_manager.py 管理步骤状态。修改任务结构时检查持久化和旧任务恢复。步骤返回结果和独立验证通过要分开报告。
- 新工具在 tools.py 实现，在 tool_registry.py 注册并检查参数与权限。写操作需要用户授权。保留工作区边界、备份机制和命令限制，测试越界及拒绝授权的情形。

## 验证

在项目根目录使用虚拟环境。先运行相关测试，再运行全套测试：

    PYTHONPATH=src .venv/bin/python -m unittest discover -s tests

模型调用测试使用模拟响应。不要把密钥、消息原文或工具输出写入调试日志。提交前检查 git diff 和 git status，排除本地配置、会话、任务数据和备份。
