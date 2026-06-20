# Marvel Agent 🦸 — 漫威宇宙问答 Agent

基于 [deepagents](https://github.com/langchain-ai/deepagents) 框架的 NL2Cypher 问答 Agent。用户用自然语言提问，Agent 自动将其翻译为 Neo4j Cypher 查询，从漫威知识图谱中检索答案。

## 架构

编排者（Orchestrator）协调 4 个子 Agent 的管道流程：

```
用户问题 → 规划 → 查 Schema → 翻译成 Cypher → 执行查询
     → 判断结果 → 可回答 → 生成答案
                → 需修正 → 修正后重试（最多 3 轮）
                → 无法回答 → 告知用户
```

- **Orchestrator** — LLM 驱动的编排者（AGENTS.md），使用 `task()` 调用子 Agent
- **translator-agent** — NL → Cypher 翻译（含本体 Schema 上下文）
- **judge-agent** — 评估查询结果是否可回答
- **refiner-agent** — 修正 Cypher 查询
- **answer-agent** — 将查询结果转为自然语言答案

## 数据源

Neo4j 图数据库，包含：
- 6 种节点：`Character`(106)、`Team`(15)、`Item`(29)、`Location`(24)、`Event`(17)、`Movie`(27)
- 7 种中文关系类型：成员、敌人、盟友、使用、来自、亲属、使者

## 快速开始

```bash
# 安装依赖
pip install -e .

# 或使用 uv
uv sync

# CLI 直接提问
python agent.py "蜘蛛侠有哪些敌人？"

# 启动 LangGraph Studio
langgraph dev
# 或 uv run langgraph dev
```

## 技术栈

- [deepagents](https://github.com/langchain-ai/deepagents) — Agent 框架
- [LangGraph](https://langchain-ai.github.io/langgraph/) — Agent 编排
- Neo4j — 图数据库
- DeepSeek — LLM 后端
- [deep-agents-ui](https://github.com/langchain-ai/deep-agents-ui) — 前端 UI

## 项目结构

```
├── agent.py                          # 主入口
├── AGENTS.md                         # 编排者管道指令
├── langgraph.json                    # LangGraph 部署配置
├── marvel_agent/
│   ├── tools.py                      # Neo4j 只读工具
│   ├── subagents.py                  # 4 个子 Agent 定义
│   ├── ontology_schema.md            # 漫威本体 Schema
│   └── prompts/                      # 各阶段 Prompt
├── skills/cypher-query-writing/      # Cypher 技能
└── data-sync/                        # 数据同步（占位）
```
