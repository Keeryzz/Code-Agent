# 03 · Agent 怎么知道该看哪些代码、遵守哪些规则

[学习地图](../README.md) · 下一篇 [任务与恢复](04-tasks.md)

**场景**　要求「给项目加一个只读工具」。只把问题发给模型，它可能猜错目录。把整个仓库发过去，很多无关代码又会挤掉真正有用的信息。

## 从仓库缩小到几个位置

| 要回答的问题 | 项目怎么做 | 这个例子里找什么 |
| --- | --- | --- |
| 仓库长什么样？ | [项目分析](../../src/mini_agent/project_analyzer.py) 扫描目录和项目特征 | 源码在 src，测试在 tests |
| 现有工具在哪定义？ | [代码搜索](../../src/mini_agent/code_search.py) 用关键词找文本，用 Python AST 找类和函数定义 | 查 ToolRegistry 的定义，再查 get_definitions 的引用 |
| 哪些片段值得发给模型？ | [上下文构建](../../src/mini_agent/codebase_context.py) 根据问题挑选、排序和限长 | 优先提供工具注册、实现和相关测试 |

AST 可以理解为 Python 解析出来的代码结构。搜索类名时，文本搜索可能命中注释，结构搜索能直接定位类定义。自动选材会避开技能说明和内置提示词，显式搜索仍可查它们。

## 项目约定如何跟着任务走

[项目规则加载器](../../src/mini_agent/project_instructions.py) 读取 AGENTS.md，限制为最多 20 份、每份最多 20,000 字节、合计最多 30,000 字符。规则作为带边界的参考放入系统上下文，不能替代程序的权限检查。

[Agent](../../src/mini_agent/agent.py) 的 instruction_scope 让一次外层请求中的规划和各步执行共用同一份规则，下次请求再刷新。执行步骤不再重复粘贴整份规则。规划时项目材料上限为 12,000 字符，单步和重新规划为 8,000 字符。这些是局部限长，整次请求仍受 [总预算](10-compaction.md) 约束。

**动手看**　运行 `.venv/bin/code-agent analyze --json`，对照实际目录，再运行 `.venv/bin/python -m unittest tests.test_agent_project_context tests.test_project_instructions tests.test_codebase_context` 检查选材与规则注入。

**自测**　修改了 AGENTS.md，为什么正在执行的第 3 步可能没看到？同一任务要用一致的约定，新请求才重新读取。
