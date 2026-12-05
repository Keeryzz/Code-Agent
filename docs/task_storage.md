
# Task Storage 模块学习笔记

对应源码：`src/mini_agent/task_storage.py`

## 1. 文件作用

TaskStorage 负责把任务状态保存到本地 JSON 文件，并在程序重新启动后读取历史任务。

它只处理数据的保存、读取和列表，不负责决定任务是否完成，也不负责执行任务。

默认保存目录是项目根目录下的 `data/tasks/`，每个任务对应一个 `<task_id>.json` 文件。

## 2. 核心类

### TaskStorage

初始化时可以指定 `storage_dir`，不指定则使用默认任务目录。

测试中可以传入临时目录，避免测试数据写入真实项目。

### save(task_state)

接收完整任务字典，使用 JSON 保存。

保存时先写入临时文件，再使用 `os.replace()` 替换目标文件，避免程序在写入一半时留下损坏的正式任务文件。

### load(task_id)

根据任务 ID 读取 JSON。

任务 ID 必须符合 32 位十六进制 UUID 格式，防止将 `../` 等路径片段拼进文件名。

### list_tasks()

读取目录下所有有效任务，跳过损坏或不可读取的文件，并按更新时间倒序排列。

## 3. 数据流

```text
TaskManager
    ↓ save(state)
TaskStorage
    ↓ JSON 序列化
data/tasks/<task_id>.json

程序重新启动
    ↓
TaskStorage.load(task_id)
    ↓ JSON 反序列化
TaskManager 恢复内存状态
```

## 4. 关键 Python 知识

- pathlib.Path：跨平台处理文件路径。
- json.dumps() / json.loads()：字典与 JSON 之间转换。
- uuid.uuid4()：生成唯一任务 ID 和临时文件名。
- os.replace()：原子替换目标文件。
- os.fsync()：请求操作系统将文件内容刷新到存储设备。
- TemporaryDirectory：在单元测试中创建隔离的临时目录。

## 5. 安全与边界

- 默认任务记录放在项目内部的 data/tasks/。
- .gitignore 会忽略任务数据，防止运行记录意外提交到 Git。
- 任务 ID 在拼接路径前会经过格式验证。
- 损坏的任务文件不会阻止其他有效任务被列出。

## 6. 当前局限

当前使用本地 JSON 文件，适合单进程、个人项目和轻量任务记录。

暂不支持多进程并发写入、数据库事务或远程任务同步。
