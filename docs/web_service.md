
# Web 业务服务（service.py）

## 1. 模块职责

`src/mini_agent/web/service.py` 是 Web 层和现有 Agent 之间的业务适配层。

它负责：

- 初始化应用配置；
- 创建和管理 Agent 实例；
- 调用 Agent 的对话、任务执行和恢复接口；
- 读取任务列表和任务详情；
- 避免多个 Web 请求同时操作同一个 Agent。

它不负责 HTTP 路由，也不重新实现 Agent Loop。

## 2. 为什么需要 Service

如果把 Agent 的创建和业务逻辑全部写在 FastAPI 路由中，路由就会同时承担：

- HTTP 参数处理；
- 配置加载；
- Agent 初始化；
- 任务执行；
- 任务存储访问；
- 异常处理。

这会让 API 层和 Agent 内部实现紧密耦合。

因此增加 `AgentService`，让路由只负责调用业务方法。

## 3. AgentService

### 初始化

```python
AgentService(
    config=None,
    agent=None,
)
```

允许传入配置和 Agent 实例。

正常运行时会按需初始化；测试时可以传入 Mock Agent，避免真实调用模型。

### `_ensure_runtime()`

负责延迟初始化：

1. 加载应用配置；
2. 创建 `TaskStorage`；
3. 创建现有 `Agent`。

Agent 使用现有 `TaskStorage`，任务仍保存在原有任务目录中。

延迟初始化的好处是：只查看健康状态时，不需要创建 Agent；只查看任务时，也不需要调用模型。

### `_require_model_access()`

在需要模型调用的操作前检查 API Key。

以下操作需要模型：

- `chat()`
- `run_task()`
- `resume_task()`

以下操作不需要模型：

- `list_tasks()`
- `get_task()`

### `chat()`

调用：

```python
Agent.chat()
```

不实现第二套对话循环。

### `run_task()`

调用：

```python
Agent.plan_and_execute()
```

完成后通过：

```python
Agent.get_task_state()
```

读取当前任务状态。

Service 返回任务 ID、状态、执行报告和完整任务状态。

### `resume_task()`

调用：

```python
Agent.resume_task()
```

任务恢复、步骤检查和恢复规则继续由现有 Agent 与 TaskManager 负责。

### `list_tasks()`

调用：

```python
Agent.list_tasks()
```

返回已有任务摘要，不需要模型 API Key。

### `get_task()`

调用：

```python
TaskStorage.load()
```

读取指定任务的完整 JSON 状态。

## 4. 为什么使用线程锁

Agent 并不是完全无状态的对象。

它内部保存：

- 对话历史 `messages`；
- 当前任务管理器 `task_manager`；
- 工具注册表；
- Planner 等组件。

如果两个 HTTP 请求同时操作同一个 Agent，可能出现状态互相干扰的问题。

因此使用：

```python
self._lock = RLock()
```

每个业务方法在执行时获取锁。

第一版选择串行执行，优先保证状态一致性，而不是追求并发吞吐量。

## 5. 与其他模块的关系

```text
FastAPI app.py
      |
      v
AgentService
      |
      +------ config.py
      |
      +------ task_storage.py
      |
      v
    Agent
      |
      +------ Planner
      |
      +------ TaskManager
      |
      +------ ToolRegistry
      |
      +------ ProjectAnalyzer
```

Service 只负责衔接，不替代现有模块。

## 6. 测试

对应测试文件：

`tests/test_web_service.py`

使用 Mock Agent 验证：

- 方法调用；
- 参数传递；
- 任务状态读取；
- API Key 检查；
- 任务存储访问。

这些测试不需要真实模型 API。

## 7. 当前限制

- 一个 Web 进程使用一个 Agent 实例。
- 同一 Agent 的业务操作通过锁串行执行。
- 第一版不支持多用户隔离。
- 第一版不支持多个 Agent 并行处理任务。
- 任务持久化仍使用现有 JSON 文件方案。
