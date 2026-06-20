"""Sub-agent definitions for the Marvel Universe Agent.

Each factory function returns a dict conforming to create_deep_agent's subagent spec.
Only the translator-agent receives the full ontology — other agents get only their
role-specific prompt.
"""

import os
from typing import Any, Dict


def _read_file(relative_path: str) -> str:
    """Read a file relative to this project root."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, relative_path)
    with open(path, encoding="utf-8") as f:
        return f.read()


def _load_prompt(name: str) -> str:
    """Load a prompt file from marvel_agent/prompts/."""
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "prompts", name)
    with open(path, encoding="utf-8") as f:
        return f.read()


def create_translator(model: Any) -> Dict[str, Any]:
    """Create translator sub-agent that converts NL questions to Cypher specs.

    This is the only agent that receives the ontology schema — it needs it to
    generate accurate node labels, relationship types, and property names.
    """
    ontology = _read_file("marvel_agent/ontology_schema.md")
    prompt = _load_prompt("translator.md")
    return {
        "name": "translator-agent",
        "description": (
            "将自然语言问题翻译成 Neo4j Cypher 查询规约。"
            "输入：用户问题 + 本体上下文。"
            "输出：{cypher, params, assumption, expected_columns}。"
        ),
        "system_prompt": ontology + "\n\n---\n\n" + prompt,
        "tools": [],
    }


def create_judge(model: Any) -> Dict[str, Any]:
    """Create judge sub-agent that evaluates query result quality."""
    prompt = _load_prompt("judge.md")
    return {
        "name": "judge-agent",
        "description": (
            "判断查询结果是否可回答问题。"
            "输入：用户问题 + Cypher + 执行结果。"
            "输出：{status: answerable|need_refine|unanswerable, reason}。"
        ),
        "system_prompt": prompt,
        "tools": [],
    }


def create_refiner(model: Any) -> Dict[str, Any]:
    """Create refiner sub-agent that fixes Cypher queries based on feedback."""
    prompt = _load_prompt("refiner.md")
    return {
        "name": "refiner-agent",
        "description": (
            "根据执行结果和 Judge 反馈修正 Cypher 查询。"
            "输入：原问题 + 原查询 + 执行结果 + Judge 反馈。"
            "输出：新 {cypher, params, assumption, expected_columns}。"
        ),
        "system_prompt": prompt,
        "tools": [],
    }


def create_answer(model: Any) -> Dict[str, Any]:
    """Create answer sub-agent that converts query results to NL answers."""
    prompt = _load_prompt("answer.md")
    return {
        "name": "answer-agent",
        "description": (
            "将最终查询结果转为自然语言回答。"
            "输入：用户问题 + 最终查询 + 结果行。"
            "输出：{answer, assumptions}。"
        ),
        "system_prompt": prompt,
        "tools": [],
    }
