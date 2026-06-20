"""Neo4j tools for the Marvel Universe Agent.

All Neo4j tools are read-only. Only MATCH/OPTIONAL MATCH/WHERE/WITH/RETURN/
ORDER BY/LIMIT/SKIP are permitted — CREATE/MERGE/DELETE/SET/REMOVE/DROP/LOAD CSV
are explicitly rejected.
"""

import os
from typing import Dict, Optional

from dotenv import load_dotenv
from langchain_core.tools import tool
from neo4j import GraphDatabase

load_dotenv()

_NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
_NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
_NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
_NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

# Write/DDL keywords — any query containing these is rejected before execution.
_FORBIDDEN_KEYWORDS = [
    "CREATE ",
    "MERGE ",
    "DELETE ",
    "SET ",
    "REMOVE ",
    "DROP ",
    "LOAD CSV",
    "CALL dbms",
    "CALL apoc.",
    "CALL db.index",
]


def _get_driver() -> GraphDatabase.driver:
    """Create a new Neo4j driver instance."""
    return GraphDatabase.driver(_NEO4J_URI, auth=(_NEO4J_USER, _NEO4J_PASSWORD))


def _check_read_only(cypher: str) -> None:
    """Raise ValueError if the Cypher query contains write/DDL keywords."""
    cypher_upper = cypher.upper().strip()
    for kw in _FORBIDDEN_KEYWORDS:
        if kw.upper() in cypher_upper:
            raise ValueError(
                f"Read-only query rejected: found forbidden keyword '{kw.strip()}'.\n"
                f"Only MATCH / OPTIONAL MATCH / WHERE / WITH / RETURN / ORDER BY / "
                f"LIMIT / SKIP are permitted."
            )


@tool(parse_docstring=True)
def get_graph_schema() -> str:
    """获取完整的图数据库 Schema：节点标签、关系类型、属性键。

    Returns:
        Formatted string describing all node labels, relationship types, and property keys.
    """
    try:
        driver = _get_driver()
        with driver.session(database=_NEO4J_DATABASE) as session:
            labels = session.run("CALL db.labels()").value("label")
            rel_types = session.run("CALL db.relationshipTypes()").value("relationshipType")
            prop_keys = session.run("CALL db.propertyKeys()").value("propertyKey")
            rel_props = session.run(
                "CALL db.schema.visualization()"
            ).data()

        schema_parts = ["## 图数据库 Schema\n"]

        schema_parts.append("### 节点标签 (Node Labels)")
        schema_parts.append(f"共 {len(labels)} 个标签:")
        for label in sorted(labels):
            schema_parts.append(f"  - `:{label}`")

        schema_parts.append("\n### 关系类型 (Relationship Types)")
        schema_parts.append(f"共 {len(rel_types)} 种关系类型:")
        for rel in sorted(rel_types):
            schema_parts.append(f"  - `[:{rel}]`")

        schema_parts.append("\n### 属性键 (Property Keys)")
        schema_parts.append(f"共 {len(prop_keys)} 个属性键:")
        for key in sorted(prop_keys):
            schema_parts.append(f"  - `{key}`")

        if rel_props:
            schema_parts.append(
                "\n### 关系属性样本 (Relationship Properties — from schema visualization)"
            )
            for entry in rel_props:
                schema_parts.append(f"  {entry}")

        return "\n".join(schema_parts)

    except Exception as e:
        return f"获取 Schema 失败: {e}"

    finally:
        driver.close()


@tool(parse_docstring=True)
def execute_read_query(cypher: str, params: Optional[Dict] = None) -> str:
    """执行只读 Cypher 查询并返回格式化结果。

    只允许：MATCH / OPTIONAL MATCH / WHERE / WITH / RETURN / ORDER BY / LIMIT / SKIP
    禁止：CREATE / MERGE / DELETE / SET / REMOVE / DROP / LOAD CSV / CALL dbms / CALL apoc

    Args:
        cypher: 只读 Cypher 查询语句。
        params: 查询参数字典（可选）。

    Returns:
        String containing the formatted query result (rows, count, or error).
    """
    # 安全校验
    try:
        _check_read_only(cypher)
    except ValueError as e:
        return str(e)

    try:
        driver = _get_driver()
        with driver.session(database=_NEO4J_DATABASE) as session:
            result = session.run(cypher, parameters=params or {})
            records = result.data()
            summary = result.consume()
            # Convert neo4j.time types to string for serialization
            rows = []
            for record in records:
                cleaned = {}
                for key, value in record.items():
                    cleaned[key] = _serialize_value(value)
                rows.append(cleaned)

            output = [
                f"查询: {cypher}",
                f"参数: {params or {}}",
                f"返回行数: {len(rows)}",
                f"可用记录数: {summary.counters.contains_updates or 0} (应为 0 — 只读)",
            ]
            if rows:
                output.append("\n--- 数据 ---")
                import json
                for i, row in enumerate(rows):
                    output.append(f"\n[行 {i + 1}]")
                    output.append(json.dumps(row, ensure_ascii=False, indent=2))

        return "\n".join(output)

    except Exception as e:
        return f"查询执行失败: {e}"

    finally:
        driver.close()


@tool(parse_docstring=True)
def list_entities(label: str, search: Optional[str] = None) -> str:
    """按节点标签列出或搜索实体。用于了解数据有哪些具体内容。

    Args:
        label: 节点标签名（如 'Character', 'Team', 'Location'）。
        search: 可选搜索关键词，匹配 name 或 name_en 字段（大小写不敏感）。

    Returns:
        String listing matching entity names, types, and descriptions (max 20).
    """
    try:
        driver = _get_driver()
        with driver.session(database=_NEO4J_DATABASE) as session:
            if search:
                records = session.run(
                    f"MATCH (n:`{label}`) "
                    f"WHERE toLower(n.name) CONTAINS toLower($search) "
                    f"OR toLower(n.name_en) CONTAINS toLower($search) "
                    f"RETURN n.name, n.name_en, n.description "
                    f"LIMIT 20",
                    search=search,
                ).data()
            else:
                records = session.run(
                    f"MATCH (n:`{label}`) "
                    f"RETURN n.name, n.name_en, n.description "
                    f"LIMIT 20"
                ).data()

        if not records:
            return f"未找到标签 '{label}' 下的实体" + (
                f" (搜索词: {search})" if search else ""
            )

        output = [f"标签: {label}"]
        if search:
            output.append(f"搜索词: {search}")
        output.append(f"结果数: {len(records)}\n")

        for r in records:
            name = r.get("n.name") or ""
            name_en = r.get("n.name_en") or ""
            desc = r.get("n.description") or ""
            display_name = f"{name}" + (f" ({name_en})" if name_en else "")
            output.append(f"- {display_name}")
            if desc:
                output.append(f"  {desc[:120]}")

        return "\n".join(output)

    except Exception as e:
        return f"列出实体失败: {e}"

    finally:
        driver.close()


@tool(parse_docstring=True)
def think_tool(thought: str) -> str:
    """结构化思考。在每次阶段切换前后调用，用于分析进展、发现差距、规划下一步。

    Args:
        thought: 当前的思考内容，用自然语言描述对问题的分析、阶段性结论、下一步计划。

    Returns:
        原样返回 thought 文本，供后续步骤参考。
    """
    return thought


def _serialize_value(value):
    """Recursively convert Neo4j types to JSON-serializable Python types."""
    import datetime
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_serialize_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    return value
