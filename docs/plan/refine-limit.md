# 修复：查询空结果时无限重试循环

## Context

当用户提一个问题但数据库中没有匹配数据时（例如"蜘蛛侠：英雄无归的主要人物都有哪些"），Agent 会进入无限重试循环：

```
execute → judge(need_refine) → refiner → execute → judge(need_refine) → ...♾️
```

**根因：** 管道编排完全由 LLM（DeepSeek）通过 `task` 工具驱动，没有程序化的重试限制。AGENTS.md 虽然写了"最多 3 轮"，但这是建议性文本，LLM 可以无视。

## 方案：用 `@wrap_tool_call` Middleware 做硬限制

写一个 Middleware 拦截 `task` 工具对 `refiner-agent` 的调用，在 state 中用整数计数器计数，达到 3 次后返回 `ToolMessage(status="error")` 阻止进一步调用。

**保持原有架构完全不变：** AGENTS.md、子 agents、prompts、skills、tools 全部不动。

## 改动文件

| 文件 | 操作 | 行数 |
|---|---|---|
| `marvel_agent/middleware.py` | **新建** | 20 行 |
| `agent.py` | **修改** | 加 1 行注册 middleware |

## 实现

### 1. 新建 `marvel_agent/middleware.py`

```python
"""Custom middleware for the Marvel Universe Agent."""

from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest


@wrap_tool_call
def enforce_refine_limit(
    request: ToolCallRequest,
    handler,
) -> ToolMessage:
    """限制 refiner-agent 最多被调用 3 次。"""
    # 只拦截 task 工具调用
    if request.tool_call.get("name") != "task":
        return handler(request)

    # 检查是否是 refiner-agent
    args = request.tool_call.get("args", {})
    subagent_type = args.get("subagent_type", "")
    if "refiner" not in subagent_type:
        return handler(request)

    # 获取/更新计数（state 直接修改）
    count = request.state.get("_refine_count", 0)
    count += 1
    request.state["_refine_count"] = count

    if count > 3:
        return ToolMessage(
            content="已达最大修正次数限制 (3次)。"
                    "数据库中可能不存在相关数据，请停止修正，直接告知用户无法回答。",
            tool_call_id=request.tool_call["id"],
            name="task",
            status="error",
        )

    return handler(request)
```

### 2. 修改 `agent.py`——注册 middleware

```python
from marvel_agent.middleware import enforce_refine_limit

agent = create_deep_agent(
    model=model,
    memory=["./AGENTS.md"],
    skills=["./skills/"],
    tools=[execute_read_query, get_graph_schema, think_tool, list_entities],
    subagents=[create_translator(model), create_judge(model),
               create_refiner(model), create_answer(model)],
    middleware=[enforce_refine_limit],   # ← 只加这一行
    backend=FilesystemBackend(root_dir=base_dir),
)
```

## 验证

- `python agent.py "蜘蛛侠：英雄无归的主要人物都有哪些"` — 3 轮内停止，返回无法回答
- `python agent.py "蜘蛛侠有哪些敌人"` — 正常返回
