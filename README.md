
# Code Agent

这是我的一个从零开始构建的轻量级 Code Agent 项目。

本项目以学习 AI Agent 的内部运行机制为主要目标，通过 Python 逐步实现一个具备工具调用、代码执行和任务处理能力的 Coding Agent。核心意义是想记录我的agent学习之路，找到自己更多问题。     ————2026年11月30日



## 项目目标

- LLM 通信与结构化响应
- Agent Loop 和 Tool Calling
- 工具注册、分发与权限控制
- 文件读写、搜索、备份、Diff 和恢复
- 自主代码修复循环
- Plan-and-Execute 任务规划
- 任务状态管理、持久化、恢复和动态重新规划
- 项目理解、测试管理、代码审查和长期记忆（后续阶段）

## 技术栈

- Python 3.10+
- DeepSeek API
- httpx
- python-dotenv
- Git / GitHub

## 当前已实现

- LLM API 调用
- 多轮对话与上下文管理
- Agent Loop 和 Tool Calling
- Tool Registry
- 文件读取、写入和搜索
- 白名单命令执行
- 文件写入授权
- 文件备份、Diff 和恢复
- 自主代码修复循环
- Planner 任务规划
- TaskManager 任务状态管理
- TaskStorage 本地 JSON 持久化
- 任务中断识别与恢复
- 执行异常后的动态重新规划

## 本地数据

任务记录默认保存在 `data/tasks/`，每个任务使用一个 JSON 文件。

该目录已加入 `.gitignore`，不会默认提交到 Git。

## 开发与测试

激活虚拟环境后运行：

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
```

## 项目学习原则

每个核心模块在 `docs/` 中有对应学习笔记，记录文件职责、关键函数、输入输出、模块关系、Agent 原理、Python 知识和当前局限。
