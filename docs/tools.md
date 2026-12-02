
# Tools 工具模块学习笔记

对应源码：`src/mini_agent/tools.py`

## 1. 文件作用

tools.py 存放 Code Agent 可以实际执行的 Python 工具函数。

LLM 只负责生成工具调用请求，真正的文件操作由 Python 完成。

目前包含四个工具：

| 工具 | 作用 |
|---|---|
| list_files | 查看目录 |
| read_file | 读取文本文件 |
| write_file | 创建或修改文件 |
| search_files | 搜索文件内容 |

## 2. 核心路径管理

### WORKSPACE_ROOT

使用：

```python
Path(__file__).resolve().parents[2]
```

获取 Code Agent 项目根目录。

所有文件工具都以这个目录作为访问边界。

### _resolve_workspace_path()

将相对路径转换成绝对路径，并检查目标是否位于项目根目录内部。

主要使用：

- Path.resolve()
- relative_to()

防止通过路径穿越或符号链接访问工作目录之外的位置。

### _is_ignored_name()

检查文件名是否属于敏感文件或禁止访问的目录。

例如：
- .git
- .venv
- .env
- SSH 私钥
- 部分密钥文件后缀

## 3. list_files()

作用：列出目录下的文件和文件夹。

核心知识：
- Path.iterdir()
- sorted()
- is_dir()

最多返回 100 个项目。

## 4. read_file()

作用：读取 UTF-8 文本文件。

输入：
- path：相对路径。

核心代码：

```python
content = target_path.read_text(encoding="utf-8")
```

通过 pathlib 读取文本内容。

限制：
- 最大读取文件大小 1 MB。
- 最多返回 20000 个字符。
- 不允许读取敏感文件。

## 5. write_file()

作用：创建或修改文本文件。

输入：
- path：目标文件路径。
- content：写入内容。
- overwrite：是否允许覆盖已有文件。

核心代码：

```python
target_path.write_text(
    content,
    encoding="utf-8",
)
```

默认不覆盖已有文件。

只有明确设置 overwrite=True 才能覆盖。

最大写入内容为 50000 个字符。

## 6. search_files()

作用：递归搜索项目中的文本文件。

输入：
- query：搜索关键词。
- path：搜索起始目录。

核心代码：

```python
os.walk(target_path)
```

递归遍历目录。

通过：

```python
dirs[:] = [...]
```

可以在遍历过程中排除不需要访问的目录。

返回：
- 文件路径
- 行号
- 匹配内容

最多返回 50 条结果。

单个文件最大搜索大小为 1 MB。

## 7. 涉及的 Python 知识

- pathlib.Path
- Path.resolve()
- relative_to()
- read_text()
- write_text()
- os.walk()
- 文件读写
- 列表推导式
- 字符串处理
- 异常处理

## 8. 安全设计

工具只允许访问项目工作目录。

同时限制文件大小、搜索结果数量，并排除敏感文件和目录。

需要注意：这些限制是基础防护，不等于完整的沙箱隔离机制。
