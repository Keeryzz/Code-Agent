
# Tools 工具模块学习笔记

对应源码：`src/mini_agent/tools.py`

## 1. 文件作用

tools.py 存放 Code Agent 可以真正执行的 Python 工具。

目前包括：

- list_files：查看目录
- read_file：读取文件
- write_file：创建或修改文件
- search_files：搜索内容
- run_command：执行白名单命令
- get_file_diff：查看修改差异
- restore_file：恢复文件

## 2. 文件备份机制

### BACKUP_ROOT

```python
BACKUP_ROOT = WORKSPACE_ROOT / ".code_agent_backups"
```

指定本地备份目录。

### _create_backup()

每次执行 write_file 前，保存原始文件内容。

备份分成两部分：

- .bak：原文件内容
- .json：备份编号、文件路径、创建时间及原文件是否存在

如果修改前文件不存在，也会创建元数据记录。

这样恢复操作就能知道应该还原原始内容，还是删除新创建的文件。

## 3. 差异对比：get_file_diff()

使用 Python 标准库 difflib。

### unified_diff()

比较备份版本与当前文件。

- -：删除的内容
- +：新增的内容
- 无标记：未发生变化的上下文

目前只比较该文件最近一次修改前后的差异。

## 4. 文件恢复：restore_file()

查找目标文件最近一次备份。

如果原文件存在，就将原始内容写回。

如果原文件原本不存在，就删除此次创建的新文件。

## 5. 重要 Python 知识

- pathlib.Path
- 文件二进制读写
- json
- uuid
- time.time_ns()
- difflib.unified_diff()
- Path.glob()
- Path.unlink()
- 异常处理

## 6. 安全设计

- 备份目录不会通过工具暴露给 LLM。
- 文件访问限制在工作区内。
- 写入前必须先备份。
- 写入默认不覆盖已有文件。
- 恢复操作需要授权。
- 文件差异输出有长度上限。

## 7. 当前局限性

目前只保留每次写入前的本地备份。

还没有实现：

- 历史备份版本选择
- 多文件事务式恢复
- 备份自动清理
- 文件修改的原子事务
- 二进制文件差异预览
