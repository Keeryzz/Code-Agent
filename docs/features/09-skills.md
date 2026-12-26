# 09 · 提示词如何复用，技能如何按需加载

[学习地图](../README.md) · 下一篇 [状态栏与压缩](10-compaction.md)

**场景**　日常问答只需要通用规则；审查代码时，还希望 Agent 检查调用方、回归风险和测试。每次都发送所有工作流程，既占窗口，又可能让不同要求互相干扰。

## 拆成两层

- **通用提示词**　[模板目录](../../src/mini_agent/prompts/) 按用途保存文本。[prompt_manager](../../src/mini_agent/prompt_manager.py) 使用 string.Template 填充美元符号标记的变量。模板中要显示字面美元符号可写 `$$`。读取结果有缓存，修改模板后重启常驻服务再观察。
- **专项技能**　[技能注册表](../../src/mini_agent/skill_registry.py) 发现各目录下的 SKILL.md。头部记录名称、说明和以竖线分隔的触发词，正文给出工作步骤。内置 [代码审查](../../src/mini_agent/skills/code-review/SKILL.md)、[修复缺陷](../../src/mini_agent/skills/bug-fix/SKILL.md)、[编写测试](../../src/mini_agent/skills/write-tests/SKILL.md) 和 [重构](../../src/mini_agent/skills/refactor/SKILL.md)。

## 例子：审查代码并补写测试

自动选择会比较触发词在原始请求里出现的位置，较早者优先，同位置优先更长匹配。因此「审查代码并补写测试」会先选代码审查。一次选择一个技能，避免把全部流程叠在一起。[Agent._select_skill](../../src/mini_agent/agent.py) 让同一外层任务的步骤沿用选择，减少中途因子步骤措辞变化而切换技能。

**动手试**　`.venv/bin/code-agent skills` 列出可用技能。若重点是测试，可在 chat 后加 `--skill write-tests`，想观察没有技能时的表现则加 `--skill off`。实际发送问题会调用模型。正式对比方法见 [评测](11-evaluation.md)。

**自测与验证**　选了 bug-fix，能自动改文件吗？技能只提供工作方法，实际写入仍看 [工具权限](02-tools.md)。运行 `.venv/bin/python -m unittest tests.test_prompt_skills` 查看自动选择、手选和关闭的差异。
