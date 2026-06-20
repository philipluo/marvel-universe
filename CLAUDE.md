# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Marvel Universe QA Agent — an NL2Cypher agent built on the `deepagents` framework (`create_deep_agent`) that answers questions about the Marvel Universe by translating natural language to Neo4j Cypher queries. Frontend uses `deep-agents-ui`.

**Status:** Implemented and verified against real Neo4j database.

## Key Design Documents

- **PLAN.md** — Full implementation plan with architecture diagrams, pipeline workflow, code templates, and implementation steps. Read this first before making any changes.

## Architecture

### Agent Pipeline (orchestrated by LLM, not Python loops)

```
User Question
  ├─ 1. write_todos → plan steps
  ├─ 2. think_tool → analyze query approach
  ├─ 3. get_graph_schema → understand the graph
  ├─ 4. task(translator-agent) → generate Cypher spec
  ├─ 5. execute_read_query(cypher) → run read-only query
  ├─ 6. task(judge-agent) → evaluate results
  │      answerable   → 7. task(answer-agent) → return answer
  │      need_refine  → 8. task(refiner-agent) → back to step 5 (max 3 rounds)
  │      unanswerable → return failure message
```

### Orchestrator Agent (AGENTS.md)
- Tools: `execute_read_query`, `get_graph_schema`, `think_tool`, `list_entities`
- Skills: `cypher-query-writing`
- System built-in tools: `task`, `write_todos`, `ls`, `read_file`

### Sub-agents (4 total, no tools — text-generation only)
- **translator-agent** — NL → Cypher spec (has access to ontology_schema.md)
- **judge-agent** — evaluate query results (status: answerable/need_refine/unanswerable)
- **refiner-agent** — fix Cypher based on execution feedback
- **answer-agent** — convert query results to natural language answer

## Project Structure

```
/
├── agent.py                    # create_deep_agent() entry point
├── AGENTS.md                   # Orchestrator identity + pipeline instructions
├── langgraph.json              # LangGraph deployment config
├── pyproject.toml              # Dependencies: deepagents, langchain-openai, neo4j, python-dotenv
├── .env / .env.example         # NEO4J_*, DEEPSEEK_* credentials
│
├── marvel_agent/
│   ├── __init__.py
│   ├── ontology_schema.md      # Marvel ontology (exported from Neo4j)
│   ├── tools.py                # Neo4j tools (4 tools)
│   ├── subagents.py            # 4 sub-agent factory functions
│   └── prompts/
│       ├── translator.md
│       ├── judge.md
│       ├── refiner.md
│       └── answer.md
│
├── skills/
│   └── cypher-query-writing/
│       └── SKILL.md            # Cypher execution skill for orchestrator
│
└── data-sync/                  # Placeholder for future data sync
    ├── __init__.py
    └── main.py
```

## Implementation Order (from PLAN.md)

1. Project scaffold (directories, pyproject.toml, .env, langgraph.json)
2. `marvel_agent/ontology_schema.md`
3. `marvel_agent/tools.py` (Neo4j connection + 4 tools)
4. `marvel_agent/prompts/` (4 prompt files)
5. `marvel_agent/subagents.py` (4 sub-agent definitions)
6. `AGENTS.md` (orchestrator pipeline instructions)
7. `agent.py` (create_deep_agent main entry)
8. `skills/cypher-query-writing/SKILL.md`
9. Verification testing

## Development Commands

- **Verify agent graph:** `python agent.py --graph` — prints Mermaid graph structure
- **Test with LangGraph SDK:** invoke via `agent.invoke({"messages": [user_msg]})`
- **Dev server:** `langgraph dev` — launches LangGraph Studio
- **Install deps:** `pip install -e .`
- **Quick Neo4j check:** `python -c "from neo4j import GraphDatabase; import os; from dotenv import load_dotenv; load_dotenv(); d=GraphDatabase.driver(os.getenv('NEO4J_URI'), auth=(os.getenv('NEO4J_USER'), os.getenv('NEO4J_PASSWORD'))); print(d.session(database=os.getenv('NEO4J_DATABASE')).run('CALL db.labels()').value('label')); d.close()"`

## Verified Neo4j Database Schema

The connected Neo4j database contains Marvel data in **Chinese**:

**6 Node Labels:** `Character` (106), `Team` (15), `Item` (29), `Location` (24), `Event` (17), `Movie` (27)

**7 Relationship Types (Chinese):**
| Type | Meaning | Direction |
|---|---|---|
| `成员` | MEMBER_OF | Character → Team |
| `敌人` | ENEMY_OF | Character ↔ Character, Character ↔ Team |
| `盟友` | ALLY_OF | Character ↔ Character, Character ↔ Team |
| `使用` | USES / WIELDS | Character → Item |
| `来自` | FROM / ORIGIN | Character → Location |
| `亲属` | RELATIVE | Character → Character |
| `使者` | AMBASSADOR | Character → Character |

**Key property fields:**
- Character: `name` (CN), `name_en` (EN), `real_name`, `species`, `abilities`, `first_appearance`
- Team: `name`, `name_en`, `type`
- Item: `name`, `type`
- Location: `name`, `type`
- Event: `event_name`, `year`
- Movie: `title`, `year`

## Key Rules

1. **Read-only queries only:** Only MATCH/OPTIONAL MATCH/WHERE/WITH/RETURN/ORDER BY/LIMIT/SKIP — never CREATE/MERGE/DELETE/SET/REMOVE/DROP
2. **Max 3 refinement rounds:** If judge returns need_refine >3 times, stop and inform user
3. **Think before act:** Use `think_tool` at each pipeline stage transition
4. **No shortcuts:** Orchestrator must follow the pipeline strictly
5. **Sub-agents are text-only:** All Neo4j operations belong to the orchestrator
6. **Ontology goes only to translator:** ontology_schema.md is concatenated only into translator-agent's system prompt, not other sub-agents
