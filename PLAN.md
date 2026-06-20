# Marvel Universe Agent — 实施计划

## Context

基于 deepagents 框架（`create_deep_agent`）开发漫威宇宙问答 Agent。
后端用 deepagents 的 sub-agent + 编排者模式，前端复用 deep-agents-ui。

## 架构

```
┌─ create_deep_agent() ──────────────────────────────────────────┐
│                                                                 │
│  编排者 Agent（Orchestrator）                                    │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ AGENTS.md → 管道工作流指令                               │    │
│  │ 工具: execute_read_query, get_graph_schema,            │    │
│  │       think_tool, list_entities                         │    │
│  │ Skills: cypher-query-writing                            │    │
│  └────────────────────────────────────────────────────────┘    │
│            │                                                    │
│    task()  │  sub-agents:                                       │
│            ▼                                                    │
│  ┌─────────────────┐   ┌──────────────┐                        │
│  │ translator-agent │   │ judge-agent  │                        │
│  │ system_prompt =  │   │ prompt 仅    │                        │
│  │ ontology_schema  │   │ judge指令    │                        │
│  │ + translator指令 │   │ 无本体       │                        │
│  └─────────────────┘   └──────────────┘                        │
│                                 ┌──────────────┐               │
│                                 │ refiner-agent│               │
│                                 │ prompt 仅    │               │
│                                 │ refiner指令  │               │
│                                 │ 无本体       │               │
│                                 └──────────────┘               │
│                                 ┌──────────────┐               │
│                                 │ answer-agent │               │
│                                 │ prompt 仅    │               │
│                                 │ answer指令   │               │
│                                 │ 无本体       │               │
│                                 └──────────────┘               │
└────────────────────────────────────────────────────────────────┘
```

## 管道流程（编排者按 AGENTS.md 执行）

```
用户问题
   │
   ├─ 1. write_todos → 规划步骤
   ├─ 2. think_tool → 思考查询方案
   ├─ 3. get_graph_schema → 了解图谱结构
   │
   ├─ 4. task(translator-agent)  ───── 生成 Cypher 规约
   │    {question, assumption, cypher, params, expected_columns}
   │
   ├─ 5. execute_read_query(cypher) ── 执行只读 Cypher
   │    {rows, row_count, rejected, error, warnings}
   │
   ├─ 6. task(judge-agent)  ────────── 评估结果
   │    {status: answerable|need_refine|unanswerable, reason}
   │
   │   answerable ──→ 7. task(answer-agent) ──→ 返回答案
   │   need_refine ──→ 8. task(refiner-agent) ──→ 回到步骤 5（最多 3 轮）
   │   unanswerable ──→ 返回失败说明
```

流程由编排者 LLM 根据 AGENTS.md 指令自觉执行，**不是手动 Python 循环**。用 `think_tool` 做结构化思考，用 `write_todos` 追踪进度。

## 项目结构

```
/Users/philipluo/projects/marvel-agent/
├── agent.py                        # create_deep_agent() 组装
├── langgraph.json                  # 部署配置
├── pyproject.toml                  # deepagents, langchain-openai, neo4j, python-dotenv
├── AGENTS.md                       # 编排者身份指令 + 管道工作流
├── .env                            # NEO4J_*, DEEPSEEK_*
├── .env.example
│
├── marvel_agent/
│   ├── __init__.py
│   ├── ontology_schema.md          # Marvel 本体
│   ├── tools.py                    # Neo4j 工具（execute_read_query, get_graph_schema, ...）
│   ├── subagents.py                # 4 个 sub-agent 定义
│   └── prompts/                    # 各阶段独立 prompt 文件
│       ├── translator.md
│       ├── judge.md
│       ├── refiner.md
│       └── answer.md
│
├── skills/
│   └── cypher-query-writing/
│       └── SKILL.md                # Cypher 执行技能（让编排者懂得如何查）
│
└── data-sync/                      # 骨架，后续
    ├── __init__.py
    └── main.py
```

## 关键文件设计

### 1. `agent.py` — 主入口

```python
import os
from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from marvel_agent.tools import execute_read_query, get_graph_schema, think_tool, list_entities
from marvel_agent.subagents import create_translator, create_judge, create_refiner, create_answer

load_dotenv()
base_dir = os.path.dirname(os.path.abspath(__file__))

model = ChatOpenAI(
    model="deepseek-chat",
    base_url=os.getenv("DEEPSEEK_BASE_URL"),
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    temperature=0.0,
)

agent = create_deep_agent(
    model=model,
    memory=["./AGENTS.md"],
    skills=["./skills/"],
    tools=[execute_read_query, get_graph_schema, think_tool, list_entities],
    subagents=[create_translator(model), create_judge(model), create_refiner(model), create_answer(model)],
    backend=FilesystemBackend(root_dir=base_dir),
)

print(agent.get_graph().draw_mermaid())
```

### 2. `agent.py` 或 `marvel_agent/subagents.py` — Sub-agent 定义

```python
def create_translator(model):
    prompt = load_prompt("translator.md")     # 翻译指令
    ontology = read_file("ontology_schema.md") # 本体（只在此加载）
    return {
        "name": "translator-agent",
        "description": "将自然语言问题翻译成 Neo4j Cypher 查询规约。输入：问题+本体上下文。输出：{cypher, params, assumption, expected_columns}。",
        "system_prompt": ontology + "\n\n---\n\n" + prompt,
        "tools": [],  # 只思考，不调用工具
    }

def create_judge(model):
    prompt = load_prompt("judge.md")  # 仅 judge 指令
    return {
        "name": "judge-agent",
        "description": "判断查询结果是否可回答问题。输入：问题+Cypher+执行结果。输出：{status, reason}。",
        "system_prompt": prompt,
        "tools": [],
    }

def create_refiner(model):
    prompt = load_prompt("refiner.md")  # 仅 refiner 指令
    return {
        "name": "refiner-agent",
        "description": "根据执行结果和 Judge 反馈修正 Cypher 查询。输入：原问题+原查询+执行结果+Judge反馈。输出：新{cypher, params, ...}。",
        "system_prompt": prompt,
        "tools": [],
    }

def create_answer(model):
    prompt = load_prompt("answer.md")  # 仅 answer 指令
    return {
        "name": "answer-agent",
        "description": "将最终查询结果转为自然语言回答。输入：问题+最终查询+结果行。输出：{answer, assumptions}。",
        "system_prompt": prompt,
        "tools": [],
    }
```

Sub-agent 无需额外工具（只负责思考和生成文本），所有 Neo4j 操作由编排者自己执行。

### 3. `AGENTS.md` — 编排者指令

编排者获得 4 个工具和系统内置工具（task, write_todos, ls, read_file 等）。

```markdown
# Marvel Universe Agent — Orchestrator

你是漫威宇宙问答 Agent 的编排者，负责协调 NL2Cypher 管道。

## Pipeline 工作流

### 阶段 1：规划
- 使用 `write_todos` 列出当前任务的全部步骤
- 使用 `think_tool` 分析问题需要哪些实体和关系

### 阶段 2：了解 Schema
- 调用 `get_graph_schema` 了解可用节点标签和关系类型
- 必要时代调用 `list_entities` 搜索特定实体名称

### 阶段 3：翻译（Translator）
- 调用 `task(subagent_type="translator-agent")` 将问题转为 Cypher
- 将问题和上下文通过 description 参数传入
- 输出包含: cypher, params, assumption, expected_columns

### 阶段 4：执行
- 调用 `execute_read_query` 执行 Cypher
- 检查执行结果（rejected/error/rows）

### 阶段 5：判断（Judge）
- 调用 `task(subagent_type="judge-agent")` 评估结果
- 传入：问题 + Cypher + 执行结果

### 阶段 6：修正或回答
- **answerable** → 跳到阶段 7
- **need_refine** → 调用 `task(subagent-type="refiner-agent")` 修正 Cypher，回到阶段 4（最多 3 轮）
- **unanswerable** → 如实告知用户

### 阶段 7：回答（Answer）
- 调用 `task(subagent_type="answer-agent")` 生成答案
- 将答案呈现给用户，包含完整的引用信息

## 规则
1. **只读原则**: 永远只执行 SELECT/MATCH 查询
2. **轮次限制**: 修正最多 3 轮，超时告知用户
3. **思考先行**: 每次阶段切换使用 think_tool
4. **不要跳过步骤**: 严格按流程执行
```

### 4. `marvel_agent/tools.py` — 工具

```python
from neo4j import GraphDatabase
from langchain_core.tools import tool

@tool(parse_docstring=True)
def get_graph_schema() -> str:
    """获取完整的图数据库 Schema：节点标签、关系类型、属性键。"""
    # CALL db.labels(), db.relationshipTypes(), db.propertyKeys(), db.schema.visualization()
    # 返回格式化的 schema 描述

@tool(parse_docstring=True)
def execute_read_query(cypher: str, params: Optional[Dict] = None) -> str:
    """执行只读 Cypher 查询并返回格式化结果。
    只允许：MATCH / OPTIONAL MATCH / WHERE / WITH / RETURN / ORDER BY / LIMIT / SKIP
    禁止：CREATE / MERGE / DELETE / SET / REMOVE / DROP / LOAD CSV / CALL dbms / CALL apoc
    参数：
        cypher: 只读 Cypher 查询语句
        params: 查询参数字典（可选）"""
    # 安全检查 → 连接 Neo4j → 执行 → 格式化返回

@tool(parse_docstring=True)
def list_entities(label: str, search: Optional[str] = None) -> str:
    """按节点标签列出或搜索实体。用于了解数据内容。
    参数：
        label: 节点标签名（如 'Character', 'Team', 'Location'）
        search: 搜索关键词（可选），匹配 name 或 name_en 字段"""
    # MATCH (n:Label) WHERE n.name CONTAINS search RETURN n.name, ... LIMIT 20

@tool(parse_docstring=True)
def think_tool(thought: str) -> str:
    """结构化思考。在每次阶段切换前后调用，用于分析进展、发现差距、规划下一步。"""
    return thought
```

### 5. `marvel_agent/ontology_schema.md` — 本体

从 Neo4j 实际 schema 导出，包含每个节点和关系的详细描述、示例 Cypher。

### 6. `prompts/` 各阶段 prompt

**translator.md**: 翻译任务说明、输出格式要求、只读规则、示例
**judge.md**: 评估标准（查准率、查全率）、三种状态如何判定
**refiner.md**: 错误类型分析、修正策略、保持查询意图
**answer.md**: 回答风格（中文）、结论优先、附来源

### 7. `langgraph.json`

```json
{
  "dependencies": ["."],
  "graphs": {
    "marvel_agent": "./agent.py:agent"
  },
  "env": ".env"
}
```

## 验证

1. `python agent.py` 打印图结构确认
2. 通过 LangGraph SDK 调用 agent.invoke({"messages": [user_msg]})
3. `langgraph dev` → LangGraph Studio 测试
4. deep-agents-ui 对接（Deployment URL: http://127.0.0.1:2024, Assistant ID: marvel_agent）

## 实施步骤

1. 项目脚手架（目录、pyproject.toml、.env、langgraph.json）
2. ontology_schema.md
3. tools.py（Neo4j 连接 + 4 个工具）
4. prompts/（4 个 prompt 文件）
5. subagents.py（4 个 sub-agent 定义）
6. AGENTS.md（编排者管道指令）
7. agent.py（create_deep_agent 主入口）
8. skills/cypher-query-writing/SKILL.md
9. 验证测试
