
# Tools 工具模块学习笔记

对应源码：`src/mini_agent/tools.py`

## 1. 文件作用

tools.py 存放 Agent 可以实际执行的 Python 工具函数。

LLM 负责决定是否调用工具，但并不会直接执行 Python 代码。

实际执行工作由 Python 完成。

目前实现了 list_files 工具，用于查看项目目录。

## 2. 核心函数：list_files()

输入：

- path：相对于项目根目录的路径，默认为当前目录。

输出：

- 字符串形式的文件和目录列表。

## 3. 关键代码解析

### WORKSPACE_ROOT

使用 pathlib 获取 Code Agent 项目根目录。

工具只能访问这个工作目录。

### Path.resolve()

将路径转换成规范的绝对路径，解析相对路径和符号链接。

### relative_to()

检查目标路径是否位于工作目录内部。

如果目标超出工作目录，则拒绝访问。

### iterdir()

读取目录下的文件和子目录。

### sorted()

将目录内容按照类型和名称排序。

## 4. 工具执行流程

```text
Tool Registry
     ↓
list_files(path)
     ↓
检查路径
     ↓
读取目录
     ↓
生成文件列表
     ↓
返回字符串
```

## 5. 涉及的 Python 知识

- pathlib.Path
- resolve()
- relative_to()
- exists()
- is_dir()
- iterdir()
- 列表推导式
- sorted()

## 6. 安全限制

目前工具只允许访问项目工作目录。

同时排除：
- .git
- .venv
- __pycache__
- .env

目前只实现目录查看，不具备文件修改和终端命令执行能力。
