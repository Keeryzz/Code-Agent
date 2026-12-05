
# Codebase Context 模块学习笔记

对应源码：`src/mini_agent/codebase_context.py`

## 1. 文件作用

CodebaseContext 负责将项目分析结果和代码搜索结果组合起来，生成适合发送给 LLM 的上下文文本。

## 2. 主要输入

- 用户任务描述 query
- 最大上下文字符数 max_chars
- 最大搜索结果数量 max_results


## 3. 主要处理过程

1. 调用 ProjectAnalyzer 获取项目结构。
2. 从较长任务描述中提取有意义的代码标识符。
3. 将多个关键词分别交给 CodeSearch 搜索，避免把完整自然语言任务直接传入搜索接口。
4. 合并多个关键词的搜索结果，并按匹配分数排序。
5. 根据任务中的类名和函数名调用 search_symbols。
6. 去除重复结果。
7. 将项目结构和代码片段组合成文本。
8. 限制最终上下文长度。

## 4. 为什么需要关键词提取？

用户任务和 Planner 生成的步骤描述可能很长。

而 CodeSearch.search() 的查询参数有 200 字符限制。

因此 CodebaseContext 不能直接把整个任务描述传给 CodeSearch。

它需要先通过正则表达式提取代码标识符，例如：

```text
Agent、Planner、TaskManager
```

然后分别搜索这些关键词，并合并搜索结果。

这样既能处理较长的自然语言任务，也能减少无意义的搜索内容。

## 5. 关键设计

CodebaseContext 负责理解和整理任务上下文。

CodeSearch 负责执行具体关键词搜索。

两者之间通过关键词列表协作，而不是直接传递没有处理的完整任务文本。
