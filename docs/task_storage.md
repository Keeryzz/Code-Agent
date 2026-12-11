
# Task Storage 模块说明

对应源码：`src/mini_agent/task_storage.py`

## 1. 模块职责

TaskStorage 负责把 Coding Task 的完整状态保存到本地 JSON 文件，并在程序重新启动后读取历史任务。

它只负责数据持久化，不决定任务如何规划、执行或恢复。

默认目录为项目根目录下的 `data/tasks/`，每个任务对应一个 `<task_id>.json` 文件。

普通 Chat 会话单独保存在该目录的 `conversations/` 子目录，由 ConversationStorage 管理。

## 2. 核心方法

### save(task_state)

接收完整任务字典。先写入随机临时文件，flush 并 fsync，再通过 os.replace() 原子替换正式 JSON，降低进程中断时留下半份文件的风险。

### load(task_id)

任务 ID 必须符合 32 位十六进制格式，随后读取并解析对应 JSON。

文件不存在或 JSON 损坏时明确抛出异常。

### list_tasks()

只扫描任务目录顶层的 `*.json`，跳过损坏或不可读取的记录，并按 updated_at 倒序排列。

不会扫描 conversations/ 子目录。

### delete(task_id)

校验任务 ID 后删除对应任务 JSON。

如果任务不存在，抛出 FileNotFoundError。

该操作只删除任务记录，不会撤销或删除 Agent 修改过的项目文件。

## 3. 数据流

```text
TaskManager
   │ save(state) / load(task_id)
   ▼
TaskStorage
   │ JSON 序列化 / 反序列化
   ▼
data/tasks/<task_id>.json
```

## 4. 关键 Python 概念

- pathlib.Path：跨平台路径处理。
- json.dumps() / json.loads()：Python 字典与 JSON 转换。
- uuid.uuid4()：生成临时文件名。
- os.fsync()：请求将文件内容刷新到存储设备。
- os.replace()：原子替换目标文件。

## 5. 安全与限制

任务 ID 在路径拼接前经过严格格式校验，避免 ../ 等路径片段。

当前采用本地 JSON 文件，适合单进程个人项目，不支持多进程并发写入或数据库事务。

任务记录可能包含任务描述、代码上下文和执行结果，应避免提交到 Git 或公开分享。
