
import re

from mini_agent.code_search import CodeSearch
from mini_agent.project_analyzer import ProjectAnalyzer


# 搜索时忽略没有太大代码定位价值的通用词
SEARCH_STOP_WORDS = {
    "the",
    "and",
    "for",
    "from",
    "with",
    "into",
    "that",
    "this",
    "please",
    "check",
    "read",
    "file",
    "files",
    "module",
    "modules",
    "project",
    "current",
    "task",
    "step",
    "expected",
    "result",
    "results",
    "src",
    "tests",
    "docs",
    "python",
    "class",
    "function",
    "method",
}

MAX_SEARCH_TERMS = 8


class CodebaseContext:
    """
    将项目结构和相关代码检索结果，
    整理成 LLM 可以理解的上下文。

    长任务描述会先提取关键词，再分别进行搜索，
    不会把整段任务描述直接传给 CodeSearch。
    """

    def __init__(
        self,
        analyzer: ProjectAnalyzer | None = None,
        code_search: CodeSearch | None = None,
    ):

        self.analyzer = analyzer or ProjectAnalyzer()

        self.code_search = (
            code_search
            or CodeSearch(self.analyzer.root)
        )

    @staticmethod
    def _identifier_terms(query: str) -> list[str]:
        """
        从较长的自然语言任务中提取有意义的代码标识符。

        例如：

        输入：
            请分析 Agent、Planner、TaskManager
            之间的调用关系。

        输出：
            ["Agent", "Planner", "TaskManager"]
        """

        tokens = re.findall(
            r"[A-Za-z_][A-Za-z0-9_]{2,}",
            query,
        )

        terms = []
        seen = set()

        for token in tokens:

            normalized = token.casefold()

            if normalized in SEARCH_STOP_WORDS:
                continue

            if normalized in seen:
                continue

            seen.add(normalized)
            terms.append(token)

            if len(terms) >= MAX_SEARCH_TERMS:
                break

        return terms

    def _search_relevant_code(
        self,
        query: str,
        max_results: int,
    ) -> list[dict]:
        """
        根据任务描述搜索相关代码。

        不直接搜索完整任务，而是分别搜索提取出的关键词，
        最后合并和去重搜索结果。
        """

        # 1. 提取关键词
        terms = self._identifier_terms(query)

        # 如果没有找到英文标识符，则使用一个不超过 200 字符的查询
        if not terms:

            short_query = query.strip()[:200]

            return self.code_search.search(
                short_query,
                max_results=max_results,
                context_lines=2,
                automatic_context=True,
            )

        # 2. 分别搜索每个关键词
        combined_results = {}

        for term in terms:

            hits = self.code_search.search(
                term,
                max_results=max_results,
                context_lines=2,
                automatic_context=True,
            )

            # 3. 合并不同关键词命中的结果
            for hit in hits:

                key = (
                    hit["path"],
                    hit["line"],
                )

                if key not in combined_results:

                    combined_results[key] = dict(hit)

                    combined_results[key]["matched_terms"] = list(
                        hit.get("matched_terms", [])
                    )

                else:

                    existing = combined_results[key]

                    # 累积不同关键词的匹配分数
                    existing["score"] += hit.get("score", 0)

                    # 合并匹配关键词，避免重复
                    existing_terms = set(
                        existing["matched_terms"]
                    )

                    for matched_term in hit.get(
                        "matched_terms",
                        [],
                    ):

                        if matched_term not in existing_terms:
                            existing["matched_terms"].append(
                                matched_term
                            )

                            existing_terms.add(matched_term)

        # 4. 优先返回匹配程度较高的结果
        results = list(combined_results.values())

        results.sort(
            key=lambda item: (
                -item["score"],
                item["path"].lower(),
                item["line"],
            )
        )

        return results[:max_results]

    def build_context(
        self,
        query: str,
        max_chars: int = 12000,
        max_results: int = 8,
    ) -> str:
        """
        根据任务内容分析项目并搜索相关代码。

        参数：
            query: 用户任务或当前执行步骤，可以是较长文本
            max_chars: 返回上下文的最大字符数
            max_results: 最多保留多少条搜索结果

        返回：
            适合发送给 LLM 的项目上下文文本
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query 不能为空")

        if (
            isinstance(max_chars, bool)
            or not isinstance(max_chars, int)
            or not 1000 <= max_chars <= 50000
        ):
            raise ValueError(
                "max_chars 必须在 1000 到 50000 之间"
            )

        if (
            isinstance(max_results, bool)
            or not isinstance(max_results, int)
            or not 1 <= max_results <= 30
        ):
            raise ValueError(
                "max_results 必须在 1 到 30 之间"
            )

        # 1. 分析整个项目结构
        summary = self.analyzer.analyze()

        # 2. 将长任务转换为多个短关键词搜索
        lexical_hits = self._search_relevant_code(
            query,
            max_results=max_results,
        )

        # 3. 提取可能的类名和函数名
        terms = self._identifier_terms(query)

        symbol_hits = []

        for term in terms:

            symbol_hits.extend(
                self.code_search.search_symbols(
                    term,
                    max_results=3,
                )
            )

        # 4. 对符号搜索结果去重
        unique_symbols = []
        seen_symbols = set()

        for item in symbol_hits:

            key = (
                item["path"],
                item["line"],
                item["name"],
            )

            if key not in seen_symbols:

                seen_symbols.add(key)
                unique_symbols.append(item)

        # 5. 构造项目上下文
        sections = [
            "# 项目代码上下文",
            (
                "以下内容由本地静态分析和代码搜索生成；"
                "它是代码导航线索，修改前仍应读取原文件确认。"
            ),
            (
                f"项目文件数：{summary['total_files']}；"
                f"Python 文件数：{summary['python_files']}。"
            ),
        ]

        if summary.get("truncated"):

            sections.append(
                "提示：项目文件数量达到扫描上限，"
                "文件清单可能不完整。"
            )

        # 6. 添加模块结构
        sections.append("\n## Python 模块结构")

        module_items = summary.get("modules", [])[:40]

        for module in module_items:

            line = f"- {module['path']}"

            if module.get("classes"):

                class_names = [
                    item["name"]
                    for item in module["classes"][:8]
                ]

                line += f"；类：{', '.join(class_names)}"

            if module.get("functions"):

                function_names = [
                    item["name"]
                    for item in module["functions"][:10]
                ]

                line += f"；函数：{', '.join(function_names)}"

            if module.get("imports"):

                import_names = [
                    item
                    if isinstance(item, str)
                    else item.get("from", "")
                    for item in module["imports"][:8]
                ]

                line += f"；导入：{', '.join(import_names)}"

            if module.get("error"):

                line += f"；解析问题：{module['error']}"

            sections.append(line)

        # 7. 添加语法解析错误
        if summary.get("parse_errors"):

            sections.append(
                "\n## 无法解析的 Python 文件"
            )

            for item in summary["parse_errors"][:8]:

                sections.append(
                    f"- {item['path']}：{item['error']}"
                )

        # 8. 添加关键词搜索结果
        sections.append(
            "\n## 关键词匹配结果"
        )

        if lexical_hits:

            for hit in lexical_hits:

                sections.append(
                    f"\n### {hit['path']}:{hit['line']}"
                    f"（匹配分数 {hit['score']}）\n"
                    f"匹配关键词："
                    f"{', '.join(hit['matched_terms'])}\n"
                    f"```text\n{hit['snippet']}\n```"
                )

        else:

            sections.append(
                "没有找到直接的关键词匹配。"
                "可以结合模块清单选择文件，"
                "再通过 read_file 确认。"
            )

        # 9. 添加类和函数定义
        sections.append(
            "\n## 相关类和函数定义"
        )

        if unique_symbols:

            for item in unique_symbols[:max_results]:

                sections.append(
                    f"\n### {item['kind']} {item['name']}"
                    f" — {item['path']}:{item['line']}\n"
                    f"```python\n{item['snippet']}\n```"
                )

        else:

            sections.append(
                "没有根据任务文本中的标识符找到对应定义。"
            )

        # 10. 添加使用要求
        sections.append(
            "\n## 使用要求\n"
            "1. 将这些结果作为项目导航线索，不要把摘要当作完整源代码。\n"
            "2. 修改前使用 read_file 读取目标文件。\n"
            "3. 需要确认调用关系时，继续搜索函数名或读取相关模块。\n"
            "4. 不要访问被排除的敏感文件或运行时数据。"
        )

        result = "\n".join(sections)

        # 11. 控制最终上下文长度
        if len(result) > max_chars:

            result = (
                result[:max_chars]
                + "\n\n[项目上下文已截断]"
            )

        return result
