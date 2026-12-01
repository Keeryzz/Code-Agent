llm.py 模块说明
1. 文件作用
llm.py 负责 Python 程序与大语言模型 API 之间的通信。它接收对话消息，向模型服务发送 HTTP 请求，解析响应，并把模型生成的文本返回给调用者。

它不负责接收终端输入，也不负责决定是否调用工具。后续 agent.py 可以调用这里的 call_llm()，而不必关心 HTTP 请求的具体细节。

对应源码：`src/mini_agent/llm.py`
2. 核心职责与边界
本模块目前负责：
- 从环境变量读取 API Key、API 地址和模型名称。
- 按 API 要求组织请求头和 JSON 请求体。
- 发送一次非流式 Chat Completions 请求。
- 检查 HTTP 请求是否成功，并处理常见网络/API 错误。
- 从响应 JSON 中提取模型回复文本。
本模块目前不负责：
- 管理完整的 Agent 对话循环（Agent Loop）。
- 判断模型回复是否要求调用工具。
- 执行文件读写、终端命令等工具。
- 保存长期记忆或管理上下文窗口。
这些职责会在后续模块中逐步实现。
3. 依赖与配置
Python 依赖
- httpx：发送 HTTP 请求并接收响应。
- python-dotenv：读取 .env 文件中的环境变量。
依赖在项目根目录的 pyproject.toml 中声明。
环境变量
项目根目录的 .env 示例：
DEEPSEEK_API_KEY=填写自己的API密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
.env 保存真实密钥，必须由 .gitignore 排除，不能提交到 GitHub。`.env.example` 只放占位值，可以提交，供其他开发者了解需要配置哪些变量。

模块通过 load_dotenv() 加载配置，再用 os.getenv() 读取。`BASE_URL` 使用 .rstrip("/") 去掉末尾斜杠，避免拼接接口路径时产生重复斜杠。

配置在模块导入时读取；修改 .env 后，通常需要重新启动 Python 进程，才能让新配置生效。
4. 核心函数：`call_llm()`
def call_llm(messages: list[dict[str, str]]) -> str:
作用： 把一组对话消息发送给模型，并返回模型生成的文本。

输入： messages，由多个字典组成的列表。每个字典通常包含 role 和 content 两个字段，例如：
messages = [
    {"role": "system", "content": "你是一个简洁、准确的 Python 助手。"},
    {"role": "user", "content": "什么是 Python？"},
]
常见的 role 有：
- system：提供模型行为指引。
- user：表示用户消息。
- assistant：表示模型此前生成的消息。
输出： str，即模型回复的文本内容，而不是完整的 HTTP 响应对象或 JSON 字典。
执行流程
1. 检查输入和 API Key：消息列表不能为空；没有读取到 API Key 时，立即抛出配置错误。
2. 准备请求头：通过 Authorization: Bearer ... 传递 API Key，并声明请求体是 JSON。
3. 准备请求体：指定模型、消息列表、非流式返回设置，以及当前代码中的思考模式设置。
4. 发送 HTTP POST 请求：将请求发送到 BASE_URL + /chat/completions，等待响应，最长等待 60 秒。
5. 检查 HTTP 状态：`raise_for_status()` 会在 HTTP 4xx/5xx 状态下抛出异常；函数将 HTTP 错误和连接类错误转换成更容易理解的 RuntimeError。
6. 解析 JSON：通过 response.json() 将响应正文转换为 Python 字典。
7. 提取回复：从 data["choices"][0]["message"]["content"] 取出第一条候选消息的文本。
8. 返回文本：将 content 返回给调用者。
简化表示：
messages
   │
   ▼
call_llm()
   │ 读取配置、组织 headers 和 payload
   ▼
HTTP POST 请求
   │
   ▼
模型 API 返回 JSON
   │
   ▼
response.json()
   │
   ▼
提取 choices[0].message.content
   │
   ▼
返回 str
5. 关键代码解析
5.1 读取配置
load_dotenv()
API_KEY = os.getenv("DEEPSEEK_API_KEY")
load_dotenv() 将 .env 中的配置加载到进程环境变量中；`os.getenv()` 按变量名读取值。这样密钥与源代码分离，不需要把真实 API Key 写进 Python 文件。
5.2 组织请求体
payload = {
    "model": MODEL,
    "messages": messages,
    "stream": False,
    "thinking": {"type": "disabled"},
}
payload 是一个 Python 字典，`httpx` 会通过 json=payload 将它序列化为 JSON 请求体。

messages 携带对话上下文；`stream=False` 表示本次等待完整响应后再处理，而不是逐段接收。`thinking` 是当前请求使用的模型参数设置，后续如需启用其他模式，应以所选模型和服务商的接口文档为准。
5.3 发送请求和检查状态
response = httpx.post(
    f"{BASE_URL}/chat/completions",
    headers=headers,
    json=payload,
    timeout=60.0,
)
response.raise_for_status()
httpx.post() 负责执行 HTTP POST 请求。`headers` 放认证等请求头，`json` 放请求数据，`timeout` 限制等待时间。

response.raise_for_status() 不负责解析模型回答；它只检查 HTTP 状态是否表示成功。网络连接错误与 HTTP 状态错误是两类不同问题，因此代码分别捕获 httpx.RequestError 和 httpx.HTTPStatusError。
5.4 解析响应
data = response.json()
content = data["choices"][0]["message"]["content"]
response.json() 把 JSON 转换为 Python 字典和列表。后面的索引与键访问沿着响应结构逐层取值，最终得到模型回复文本。

如果服务返回的数据结构不符合预期，代码会抛出带有返回数据的错误，便于排查。
6. 与其他模块的关系
目前 llm.py 可以单独测试，尚未要求 agent.py 调用它。后续模块关系预计是：
用户输入
   │
   ▼
agent.py（组织消息、控制 Agent 流程）
   │
   ▼
llm.py: call_llm(messages)
   │
   ▼
模型 API
   │
   ▼
返回模型文本给 agent.py
agent.py 负责“何时调用模型、传什么消息、拿到结果后做什么”；`llm.py` 负责“如何把消息发给模型并取回文本”。这种职责分离可以让 Agent 主流程保持清晰，也方便以后替换模型服务或调整 HTTP 通信实现。
7. 如何测试
在项目根目录激活虚拟环境，并确保 .env 已正确配置：
cd "$HOME/code agent"
source .venv/bin/activate
执行下面的独立测试：
python - <<'PY'
from mini_agent.llm import call_llm

messages = [
    {"role": "system", "content": "你是一个简洁、准确的 Python 助手。"},
    {"role": "user", "content": "请只回复：LLM 通信成功"},
]

answer = call_llm(messages)
print("模型回复：")
print(answer)
PY
预期结果： 终端打印模型返回的文本。模型措辞不一定与测试提示完全一致；重点是请求成功、程序拿到字符串并输出。
8. 当前实现的边界与后续改进
这是用于学习通信基础的第一个版本，仍有一些有意保留的简化：
- 目前是同步、非流式请求；没有逐 token 输出。
- 当前只提取第一条候选消息的文本，不处理工具调用返回。
- 尚未实现自动重试、请求日志、速率限制或更细致的错误分类。
- response.json() 的 JSON 解码错误尚未单独转换为自定义错误。
- 当前假设模型响应中存在 choices[0].message.content，如果更换 API 服务或响应格式，需要相应调整解析逻辑。
后续实现 Agent Loop 和 Tool Calling 时，再根据实际需要扩展，不在本阶段提前增加复杂度。
9. 本模块需要掌握的知识
- 模块化设计：把模型通信与 Agent 流程分开。
- 函数输入输出：输入 messages，输出模型回复字符串。
- 环境变量：将 API 密钥与源代码分离。
- HTTP POST：向服务端发送请求数据。
- JSON 与 Python 字典：理解请求序列化和响应解析。
- 异常处理：区分 HTTP 状态错误与网络请求错误。
