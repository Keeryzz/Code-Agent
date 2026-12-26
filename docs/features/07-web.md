# 07 · Web 端如何看进度、确认修改和停止运行

[学习地图](../README.md) · 下一篇 [上下文诊断](08-usage.md)

**场景**　你提交了一个修改任务，页面很久没出回答。这时要能分辨程序正在等模型、执行工具、等你确认，还是已经失败。

## 一次提交经过哪些地方

1. [页面](../../src/mini_agent/web/static/index.html) 提供会话、工作模式、技能和权限选项。[前端脚本](../../src/mini_agent/web/static/app.js) 提交后台作业并保存作业 ID，约每 500 毫秒查询一次进度。[样式表](../../src/mini_agent/web/static/styles.css) 处理窄屏布局。
2. [作业管理](../../src/mini_agent/web/jobs.py) 在后台执行，[服务层](../../src/mini_agent/web/service.py) 连接会话、任务和 Agent。交互式写入会显示差异，等待与本次预览匹配的答复，超过 300 秒未答复会拒绝。
3. [运行记录](../../src/mini_agent/runtime.py) 通过 ContextVar 让内部调用找到本次 Run。事件既能更新页面，也会按行写入 `data/traces/` 下的 JSONL 文件，用阶段、耗时和状态定位问题。要看完整问答仍需打开会话。

## 刷新、重启、停止分别会发生什么

| 想做的事 | 应该找什么 | 限制 |
| --- | --- | --- |
| 回看昨天聊了什么 | 会话 ID | 详见 [历史恢复](06-history.md) |
| 刚刷新页面，找回运行进度 | 当前标签页 sessionStorage 中的作业 ID | 后端进程仍需保有该作业 |
| 服务重启后接着做多步任务 | 已落盘的任务 ID | 见 [任务恢复](04-tasks.md) |
| 排查某次运行慢在哪 | 运行轨迹 ID | 轨迹用于诊断，不能据此重新执行 |

**动手试**　在项目根目录运行 `.venv/bin/python -m uvicorn mini_agent.web.app:app --host 127.0.0.1 --port 8000`，打开 [本地页面](http://127.0.0.1:8000)，可先试离线评测。服务没有登录保护，保持本机访问。

**自测与验证**　按下停止，已经写好的文件会自动恢复吗？停止请求在程序检查点生效，进行中的调用可能要等它返回，已完成的写入仍在。运行 `.venv/bin/python -m unittest tests.test_web_app tests.test_web_frontend_ui tests.test_web_service` 检查接口和页面行为。
