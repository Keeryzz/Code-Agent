
# Tools 工具模块学习笔记

对应源码：`src/mini_agent/tools.py`

## 1. 文件作用

tools.py 存放 Code Agent 可以实际执行的 Python 工具函数。

目前支持：

| 工具 | 作用 |
|---|---|
| list_files | 查看项目目录 |
| read_file | 读取文本文件 |
| write_file | 创建或修改文件 |
| search_files | 搜索文件内容 |
| run_command | 执行允许的开发检查命令 |

## 2. 文件操作工具

### _resolve_workspace_path()

负责将相对路径转换成项目内部绝对路径，并进行路径安全检查。

### list_files()

列出指定目录中的文件和文件夹。

### read_file()

读取 UTF-8 文本文件。

### write_file()

创建或修改文件，默认不覆盖已有文件。

### search_files()

使用 os.walk() 递归搜索文本文件。

## 3. 命令执行工具：run_command()

函数定义：

```python
def run_command(command: str) -> str:
```

输入：
- command：需要执行的白名单命令。

输出：
- 命令名称
- 执行状态
- 退出码
- 标准输出 stdout
- 标准错误 stderr

## 4. 核心代码解析

### subprocess.run()

使用 Python 创建子进程并执行外部程序。

### sys.executable

获取当前 Python 解释器路径。

这样可以确保命令使用当前虚拟环境中的 Python。

### cwd

指定命令执行目录，本项目固定为工作区根目录。

### capture_output

捕获标准输出和标准错误。

### timeout

限制最长运行时间，防止进程无限运行。

### shell=False

不通过 Shell 解析模型提供的字符串，降低 Shell 命令注入风险。

### returncode

表示命令退出状态，通常 0 表示成功。

## 5. 命令白名单

当前只允许：

```text
python -m compileall -q src
python -m unittest discover
git status --short
```

拒绝其他命令。

这是第一版受限执行机制，并不是完整的操作系统沙箱。

## 6. 执行流程

```text
模型请求 run_command
       ↓
检查命令是否在白名单中
       ↓
subprocess.run()
       ↓
获取执行结果
       ↓
整理 stdout、stderr、returncode
       ↓
返回 Tool Registry
```

## 7. 涉及的 Python 知识

- subprocess
- sys.executable
- Path
- 子进程
- 标准输出和标准错误
- 退出码
- 超时控制
- 字典映射
- 异常处理

## 8. 安全限制

- 只执行固定白名单命令。
- 不开放任意 Shell。
- 固定工作目录。
- 设置命令超时时间。
- 限制输出长度。

注意：unittest 会执行项目测试代码，因此白名单并不等于完整沙箱。
