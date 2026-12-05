
# Project Analyzer 模块学习笔记

对应源码：`src/mini_agent/project_analyzer.py`

## 1. 文件作用

ProjectAnalyzer 负责扫描项目文件，并通过 Python AST 提取项目结构。

它不执行项目代码，只做静态分析。

## 2. 主要功能

- 遍历项目文件。
- 排除虚拟环境、缓存、密钥和运行时数据。
- 识别 Python 模块。
- 提取类、函数和方法。
- 提取 import 和 from import 关系。
- 提取函数内部调用的名称。
- 记录语法解析错误。
- 限制最大扫描文件数量和单文件大小。

## 3. 核心类

### ProjectAnalyzer

初始化时指定项目根目录和扫描限制。

### analyze()

扫描整个项目，返回统一的结构化字典。

### _analyze_python_file()

读取单个 Python 文件，通过 ast.parse() 生成 AST，再提取模块结构。

### _CallCollector

使用 ast.NodeVisitor 遍历函数调用节点，收集调用名称。

## 4. AST 的作用

普通文本只能看到源代码字符。

AST 能识别代码的结构，例如：

- ClassDef：类定义
- FunctionDef：函数定义
- AsyncFunctionDef：异步函数定义
- Import：模块导入
- ImportFrom：指定对象导入
- Call：函数调用

## 5. 模块关系

```text
ProjectAnalyzer
      ↓
遍历项目文件
      ↓
读取 Python 源码
      ↓
ast.parse()
      ↓
提取类、函数、导入和调用名称
      ↓
返回项目结构摘要
```

## 6. 涉及的 Python 知识

- pathlib.Path
- os.walk()
- AST 抽象语法树
- ast.NodeVisitor
- 异常处理
- 类型注解
- 列表和字典

## 7. 当前局限

- 只能静态分析，不能完整还原运行时行为。
- 调用名称不一定能准确解析到跨文件目标。
- 动态导入和反射不容易分析。
- 当前重点支持 Python。
