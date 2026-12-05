
# Code Agent

这是我的一个从零开始构建的轻量级 Code Agent 项目。

本项目以学习 AI Agent 的内部运行机制为主要目标，通过 Python 逐步实现一个具备工具调用、代码执行和任务处理能力的 Coding Agent。核心意义是想记录我的agent学习之路，找到自己更多问题。     ————2026年11月30日


## 项目目标

让 Agent 能够：

- 理解用户提出的开发任务
- 分析项目结构和相关代码
- 制定执行计划
- 调用工具完成代码操作
- 记录和恢复任务状态
- 根据执行错误动态调整计划
- 修改代码并运行测试
- 检查代码差异并汇报结果

## 技术栈

- Python 3.10+
- DeepSeek API
- httpx
- python-dotenv
- Git / GitHub

## 当前已实现

### Agent 基础能力

- LLM API 调用
- 多轮对话和上下文管理
- Agent Loop
- Tool Calling
- Tool Registry

### 开发工具

- 文件读取、写入和搜索
- 白名单命令执行
- 文件写入授权
- 文件备份
- Diff 差异检查
- 文件恢复

### 自主任务管理

- 自主代码修复循环
- Planner 任务规划
- TaskManager 状态管理
- TaskStorage JSON 持久化
- 任务中断识别和恢复
- 动态重新规划

### 项目理解能力

- ProjectAnalyzer 项目结构分析
- Python AST 类和函数提取
- 模块导入关系提取
- CodeSearch 关键词搜索
- AST 符号搜索
- CodebaseContext 项目上下文构建
- Planner 结合项目上下文制定计划

## 运行环境

建议使用 Python 虚拟环境，并在项目根目录配置 `.env`。

不要将包含 API Key 的 `.env` 文件提交到 Git。

## 项目测试

激活虚拟环境后运行：

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
```

## 本地任务数据

任务记录默认保存在 `data/tasks/`。

该目录属于本地运行数据，不应提交到 GitHub。

## 文档

每个核心 Python 模块在 `docs/` 中都有相应学习笔记，记录文件职责、关键函数、输入输出、模块关系、Agent 原理和当前局限。
