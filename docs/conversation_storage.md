
# Conversation Storage 模块说明

对应源码：`src/mini_agent/conversation_storage.py`

## 1. 模块职责

ConversationStorage 负责普通 Chat 会话的本地持久化。

每个普通对话保存为一个独立 JSON 文件，记录会话 ID、标题、创建和更新时间，以及用户与 Agent 面向用户的消息。

它只负责数据读写，不负责调用 LLM、管理 Agent Loop 或渲染网页。

## 2. 数据结构

```json
{
  "conversation_id": "chat-<32位十六进制ID>",
  "type": "chat",
  "title": "分析登录模块",
  "created_at": "UTC 时间",
  "updated_at": "UTC 时间",
  "messages": [
    {
      "role": "user",
      "content": "帮我分析登录模块",
      "timestamp": "UTC 时间"
    },
    {
      "role": "assistant",
      "content": "先检查认证入口。",
      "timestamp": "UTC 时间"
    }
  ]
}
```

普通会话 ID 使用 `chat-` 前缀，与 Coding Task 的 task_id 区分。

## 3. 标题生成

`generate_title(text, max_length=36)` 根据首条用户输入生成标题，不调用模型 API，因此没有额外 Token 成本或网络延迟。

它会压缩空白、移除少数常见请求前缀，并限制标题长度。

这属于规则提取，不理解复杂语义；后续可以根据实际标题效果调整规则。

## 4. 核心方法

- `create(first_message)`：创建普通会话元数据并保存。
- `save(record)`：将会话字典写入 JSON，采用临时文件和原子替换。
- `load(conversation_id)`：校验 ID 后读取会话。
- `append_message(conversation_id, role, content)`：保存一条用户或 Agent 消息，并记录 UTC 时间。
- `list_conversations()`：返回历史列表需要的摘要。
- `delete(conversation_id)`：删除普通会话记录。

## 5. 文件布局

普通对话保存在配置任务目录下的 `conversations/` 子目录：

```text
data/tasks/
├── <task_id>.json
└── conversations/
    └── chat-<conversation_id>.json
```

TaskStorage 只扫描任务目录顶层的 `*.json`，不会把普通对话误识别为任务。

## 6. 关键 Python 概念

- `pathlib.Path`：构造存储路径。
- `uuid.uuid4().hex`：生成唯一会话 ID。
- `json.dumps/loads`：JSON 序列化和反序列化。
- `os.replace`：原子替换文件。
- 类型注解：明确数据结构和方法参数。

## 7. 安全与限制

会话 ID 在拼接路径前必须匹配固定格式，避免路径穿越。

当前使用本地 JSON，适合单进程个人使用，不提供数据库事务或多进程并发写保护。

消息可能包含用户提供的代码或项目细节，应保护本地数据目录。
