# Code Agent 功能学习地图

忘了项目怎么运转时，先想一个需求：**「修复空字符串导致的报错，并补回归测试。」** 沿着下面的路径回忆一次，再挑不熟的部分深入。编号按运行逻辑排列，不代表提交时间。

## 五分钟找回主线

1. **接到请求**　[01 工作模式和循环](features/01-agent-loop.md) 决定如何处理问题。[03 项目理解](features/03-project.md) 提供规则和相关代码，[09 技能](features/09-skills.md) 补充排查方法。
2. **开始做事**　如果选择分步任务，[04 规划](features/04-tasks.md) 保存进度。每一步都能回到对话循环，模型提出动作，[02 工具层](features/02-tools.md) 判断能否执行，再把结果交回模型。
3. **确认结果**　[05 验证与修复](features/05-repair.md) 根据真实检查判断是否需要继续。回到网页时，[06 会话](features/06-history.md) 恢复问答证据，[07 作业](features/07-web.md) 展示执行进度。
4. **复盘改进**　[08 用量诊断](features/08-usage.md) 找出输入变长的原因，[10 压缩](features/10-compaction.md) 控制每轮预算，[11 评测](features/11-evaluation.md) 比较不同提示词和技能组合的效果。

## 按问题查找

| 我想弄懂什么 | 对应笔记 |
| --- | --- |
| 为什么模型能操作本地文件？怎样防止反复调用？ | [01 · 路由与 Agent 循环](features/01-agent-loop.md) |
| 谁能写入？确认期间文件变了怎么办？ | [02 · 工具、授权与恢复](features/02-tools.md) |
| 怎样找相关源码并遵守 AGENTS.md？ | [03 · 项目分析、检索与规则](features/03-project.md) |
| 程序中断后从哪一步继续？ | [04 · 规划、重规划和任务恢复](features/04-tasks.md) |
| 为什么完成了却显示未验证？ | [05 · 独立验收和自动修复](features/05-repair.md) |
| 刷新后如何接着追问，文件变了怎么办？ | [06 · 消息校验与会话恢复](features/06-history.md) |
| 如何看进度、批准修改和停止任务？ | [07 · Web 与运行轨迹](features/07-web.md) |
| 输入为什么多，缓存有没有命中？ | [08 · 重复检测和用量统计](features/08-usage.md) |
| 如何让不同任务采用不同工作方法？ | [09 · 提示词与技能](features/09-skills.md) |
| 状态栏数字怎么看，超长对话会丢什么？ | [10 · 状态栏与上下文压缩](features/10-compaction.md) |
| 怎么知道某项提示词修改是否有效？ | [11 · A/B/C 评测](features/11-evaluation.md) |

## 如何用这组笔记学习

在 WSL 项目根目录运行各篇末尾的测试，默认使用已安装项目的 .venv。首次配置见 [项目说明](../README.md) 和 [部署说明](deployment.md)。例子用于推演流程，具体运行结果以本地代码和报告为准。

以后新增功能时，先找现有主题。能用同一场景解释的改动直接更新原篇。只有出现新的独立问题时才新建一篇，写清 **遇到的问题 → 做了什么 → 数据如何流动 → 举例走一遍 → 不能保证什么 → 源码入口和验证方法**。复习时先遮住自测答案，再运行测试检验自己的理解。

## 旧版模块笔记

以下保留早期实现细节，部分参数和流程已经变化。例如旧版 agent.md 中的 15 轮已调整为 20 轮。了解当前行为优先看上面的功能笔记、源码和测试。

- 入口与模型　[Agent](agent.md) · [CLI](cli.md) · [配置](config.md) · [模型调用](llm.md)
- 代码理解　[分析](project_analyzer.md) · [搜索](code_search.md) · [上下文](codebase_context.md) · [项目规则](project_instructions.md)
- 执行与存储　[工具注册](tool_registry.md) · [工具实现](tools.md) · [规划](planner.md) · [任务管理](task_manager.md) · [任务存储](task_storage.md) · [会话存储](conversation_storage.md)
- Web　[应用](web_app.md) · [请求结构](web_schemas.md) · [服务](web_service.md) · [页面](web_frontend.md) · [样式](web_frontend_css.md) · [交互](web_frontend_js.md)
