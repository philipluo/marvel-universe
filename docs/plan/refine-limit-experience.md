# 心路历程：从改 Prompt 到用 Middleware 的演进

## 背景

用户发现一个 bug：问"蜘蛛侠：英雄无归的主要人物都有哪些"时，Agent 会死循环——不断重复 execute → judge(need_refine) → refiner 的循环，永不停歇。原因是这个电影不在数据库中，query 永远返回空，但 judge 总想着"再修一次查询"，refiner 就跟着不断变花样重试。

## 方案 1：只改 Prompt

**思路：** 在 AGENTS.md 和 judge.md 里写清楚"最多 3 轮"，让 LLM 记住不要超限。

**被拒原因：** 用户指出改 prompt 不靠谱——LLM 可以不听。说得对，这就像在便签上写"别忘事"，LLM 读不读、听不听都没保证。关键是这个问题已经真实出现了，prompt 不是 3 轮限制的可靠手段。

## 方案 2：重写 Pipeline，用 Python for 循环

**思路：** 既然 LLM 靠不住，干脆把整个 NL2Cypher 管道封装成一个 Python 函数，用 `for attempt in range(3)` 来控制循环。新建 `pipeline.py`，函数内部直接调 LLM 和 Neo4j 工具。

**被拒原因：** 用户说"这样看起来好像倒回到 LangGraph 时代，手动去做 state 的控制，不够纯粹"。说得对——这相当于放弃了 deepagents 框架，自己手写了一个控制流。虽然能解决问题，但破坏了项目已有的架构一致性。

## 方案 3：用 LangGraph StateGraph 做显式图（反面例子）

**思路：** 既然 deepagents 底层是 LangGraph，那直接用 StateGraph 定义节点和条件边，用 Python `route_after_judge()` 函数做 routing，计数在 `PipelineState.refinement_count` 字段里。

### Pipeline Graph 设计

```
User Question
     │
     ▼
┌────────────┐
│ fetch_schema│  获取图数据库 Schema
└─────┬──────┘
      │
      ▼
┌────────────┐
│ translate  │  调用 LLM 翻译 NL → Cypher
└─────┬──────┘
      │
      ▼
┌────────────┐
│ execute    │  执行只读 Cypher 查询
└─────┬──────┘
      │
      ▼
┌────────────┐
│ judge      │  调用 LLM 评估查询结果
└──┬──┬──┬───┘
   │  │  │
   │  │  └── need_refine ───→ ┌────────┐
   │  │                        │ refine │  refinement_count +1
   │  │                        └───┬────┘
   │  │                            │
   │  │          (返回 execute,    │
   │  │          除非 count ≥ 3)   │
   │  └────────────────────────────┘
   │
   │  unanswerable
   │
   ▼
┌──────────┐
│  fail    │  返回无法回答
└──────────┘

   │  answerable
   │
   ▼
┌──────────┐
│ answer   │  调用 LLM 生成自然语言回答
└────┬─────┘
     │
     ▼
   返回答案
```

**关键：** `judge → refine → execute` 的边由 Python 条件函数路由：

```python
def route_after_judge(state: PipelineState) -> str:
    if state["judge_status"] == "answerable":
        return "answer"
    elif state["judge_status"] == "unanswerable":
        return "unanswerable_end"
    elif state["judge_status"] == "need_refine":
        if state["refinement_count"] >= 2:  # 0-indexed → 最多 3 轮
            return "unanswerable_end"       # 代码级硬限制，LLM 无法绕过
        return "refine"
```

### 涉及文件

| 文件 | 操作 | 说明 |
|---|---|---|
| `marvel_agent/pipeline.py` | **新建** | LangGraph StateGraph — pipeline 的图定义 |
| `marvel_agent/tools.py` | **修改** | 添加 `run_qa_pipeline` 工具，供外层的 `create_deep_agent` 使用 |
| `agent.py` | **修改** | 注册新工具，不再注册子 agents |
| `AGENTS.md` | **修改** | 简化为"直接调用 `run_qa_pipeline` 工具回答" |
| `marvel_agent/subagents.py` | **保留不动** | 文件保留，pipeline 内部直接使用 prompt |
| `marvel_agent/prompts/*.md` | **保留不动** | pipeline 内部直接读取 |
| `skills/cypher-query-writing/SKILL.md` | **保留不动** | 不再被外层 agent 加载 |

### 各文件改动详情

#### 1. 新建 `marvel_agent/pipeline.py`

```python
"""NL2Cypher QA pipeline — built as a LangGraph StateGraph."""

from typing import TypedDict, Optional, Literal
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import json, os
from marvel_agent.tools import get_graph_schema, execute_read_query


class PipelineState(TypedDict):
    question: str
    schema: str
    cypher: str
    params: dict
    assumption: str
    expected_columns: list
    query_results: str
    judge_status: str
    judge_reason: str
    answer: str
    refinement_count: int  # ← 程序化计数器!


def create_pipeline(model: ChatOpenAI) -> CompiledStateGraph:
    """Create the NL2Cypher pipeline as a LangGraph StateGraph."""
    ontology = _read_file("marvel_agent/ontology_schema.md")
    translator_prompt = _read_file("marvel_agent/prompts/translator.md")
    judge_prompt = _read_file("marvel_agent/prompts/judge.md")
    refiner_prompt = _read_file("marvel_agent/prompts/refiner.md")
    answer_prompt = _read_file("marvel_agent/prompts/answer.md")

    def fetch_schema(state):
        schema = get_graph_schema.invoke({})
        return {"schema": schema}

    def translate(state):
        system = ontology + "\n\n---\n\n" + translator_prompt
        response = model.invoke([SystemMessage(system), HumanMessage(state["question"])])
        spec = json.loads(response.content)
        return {"cypher": spec["cypher"], "params": spec.get("params", {}),
                "assumption": spec.get("assumption", ""),
                "expected_columns": spec.get("expected_columns", [])}

    def execute(state):
        results = execute_read_query.invoke({"cypher": state["cypher"], "params": state["params"]})
        return {"query_results": results}

    def judge(state):
        msg = f"用户问题：{state['question']}\nCypher 查询：{state['cypher']}\n查询结果：\n{state['query_results']}"
        response = model.invoke([SystemMessage(judge_prompt), HumanMessage(msg)])
        j = json.loads(response.content)
        return {"judge_status": j["status"], "judge_reason": j["reason"]}

    def refine(state):
        msg = (f"用户问题：{state['question']}\n原 Cypher：{state['cypher']}\n"
               f"参数：{state['params']}\n执行结果：\n{state['query_results']}\n"
               f"Judge 反馈：{state['judge_reason']}\n修正轮次：{state['refinement_count'] + 1}")
        response = model.invoke([SystemMessage(refiner_prompt), HumanMessage(msg)])
        spec = json.loads(response.content)
        return {"cypher": spec["cypher"], "params": spec.get("params", {}),
                "assumption": spec.get("assumption", ""),
                "expected_columns": spec.get("expected_columns", []),
                "refinement_count": state["refinement_count"] + 1}

    def answer(state):
        msg = f"用户问题：{state['question']}\n最终查询：{state['cypher']}\n查询结果：\n{state['query_results']}"
        response = model.invoke([SystemMessage(answer_prompt), HumanMessage(msg)])
        a = json.loads(response.content)
        return {"answer": a["answer"]}

    def unanswerable(state):
        return {"answer": f"抱歉，无法回答您的问题。原因：{state['judge_reason']}"}

    # 条件路由（Python 函数，不是 LLM 决定）
    def route_after_judge(state) -> Literal["answer", "refine", "unanswerable_end"]:
        if state["judge_status"] == "answerable":
            return "answer"
        elif state["judge_status"] == "unanswerable":
            return "unanswerable_end"
        elif state["judge_status"] == "need_refine":
            if state["refinement_count"] >= 2:  # 0 1 2 → max 3
                return "unanswerable_end"
            return "refine"

    # 构建图
    builder = StateGraph(PipelineState)
    builder.add_node("fetch_schema", fetch_schema)
    builder.add_node("translate", translate)
    builder.add_node("execute", execute)
    builder.add_node("judge", judge)
    builder.add_node("refine", refine)
    builder.add_node("answer", answer)
    builder.add_node("unanswerable_end", unanswerable)

    builder.add_edge("fetch_schema", "translate")
    builder.add_edge("translate", "execute")
    builder.add_edge("execute", "judge")
    builder.add_conditional_edges("judge", route_after_judge)
    builder.add_edge("refine", "execute")
    builder.add_edge("answer", END)
    builder.add_edge("unanswerable_end", END)

    builder.set_entry_point("fetch_schema")
    return builder.compile()


def run_qa_pipeline(question: str, model: ChatOpenAI) -> str:
    pipeline = create_pipeline(model)
    result = pipeline.invoke({"question": question, "refinement_count": 0})
    return result.get("answer", "抱歉，处理问题时出现错误。")
```

#### 2. 修改 `marvel_agent/tools.py`

```python
from marvel_agent.pipeline import run_qa_pipeline as _run_pipeline

_qa_model = None

def set_qa_model(model):
    global _qa_model
    _qa_model = model

@tool(parse_docstring=True)
def run_qa_pipeline(question: str) -> str:
    """回答关于漫威宇宙的问题。自动处理：Schema获取 → NL→Cypher翻译 → 执行 → 评估 → 自动修正(最多3轮) → 最终回答。

    这是回答漫威问题的唯一方式——不要自己模拟管道步骤。

    Args:
        question: 用户关于漫威宇宙的自然语言问题。

    Returns:
        自然语言形式的答案。
    """
    if _qa_model is None:
        return "错误：管道模型未初始化"
    return _run_pipeline(question, _qa_model)
```

#### 3. 修改 `agent.py`

```python
from marvel_agent.tools import run_qa_pipeline, set_qa_model

set_qa_model(model)  # 注册模型到管道工具

agent = create_deep_agent(
    model=model,
    memory=["./AGENTS.md"],
    tools=[run_qa_pipeline],
    subagents=[],  # 不再需要子 agents
    backend=FilesystemBackend(root_dir=base_dir),
)
```

#### 4. 简化 `AGENTS.md`

```markdown
# Marvel Universe Agent — 漫威宇宙问答 Agent

你是漫威宇宙问答助手。当用户提出关于漫威宇宙的问题时，使用 `run_qa_pipeline` 工具回答。

## 规则

1. **直接调用工具**：不要自己执行查询步骤，使用 `run_qa_pipeline` 即可
2. **呈现结果**：将工具返回的答案直接呈现给用户
3. **非漫威问题**：如实告知用户这不是漫威相关问题
```

**被拒原因：** 用户指出这个方案和方案 2 没有本质区别——都是抛开了 deepagents，回到了原始的 LangGraph。我不想离开 deepagents 框架，我想用框架本身的能力解决问题。

## 方案 4（终版）：用 `@wrap_tool_call` Middleware

**转折点：** 我开始读 deepagents 内部的 middleware 源码。

之前总觉得 middleware 是个黑盒，不敢碰。但读了之后发现：
1. `@wrap_tool_call` 是框架原生装饰器，能拦截任意工具调用
2. 拦截时可以读 `request.tool_call`（工具名和参数）和 `request.state`（agent 状态）
3. `ToolCallLimitMiddleware` 已经在做类似的事情（限制工具调用总次数）

灵感来了：**我不需要改动现有架构的任何一个环节。** 只需要在 `task` 工具被调用并指向 `refiner-agent` 时，检查 state 中的计数器，超过 3 次就返回 `ToolMessage(status="error")`。工具执行层看到一个 error，就不会继续推进 refine 流程。

**实现：** 20 行的 middleware 文件 + agent.py 加一行注册。

**为什么这次是对的：**
- ✅ 完全使用 deepagents 框架 — `@wrap_tool_call` 是原生装饰器
- ✅ 现有代码零改动 — 子 agents、prompts、AGENTS.md、skills 全部原样
- ✅ 硬限制 — 计数在 state，第 4 次调用直接 error
- ✅ 最小侵入 — 一个文件 + 一行注册

## 教训

1. **别过早否定框架** — 一开始觉得 deepagents 的 middleware 是"复杂的东西"，下意识绕开了。其实它恰恰是最合适的工具。
2. **先读源码再设计** — 读了 `types.py` 和 `tool_call_limit.py` 才发现的 `@wrap_tool_call`。如果在方案 1 之前就先读了，能省很多弯路。
3. **用户的坚持是对的** — 他说"prompt 不靠谱"、"不能用原始 LangGraph"、"要用 deepagents 的能力"。每次追问都让方案更接近框架原生的解法。
4. **最小改动原则** — 到最后一个解决方案比别人想到的越小越好。20 行代码解决问题，其他文件完全不动。
