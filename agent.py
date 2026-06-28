"""Marvel Universe Agent — Main entry point.

Assembles the deep agent with tools, skills, sub-agents, and memory,
then launches the CLI if run directly.
"""

import os
import sys

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend

from marvel_agent.tools import (
    execute_read_query,
    get_graph_schema,
    list_entities,
    think_tool,
)
from marvel_agent.middleware import EnforceRefineLimit
from marvel_agent.subagents import (
    create_answer,
    create_judge,
    create_refiner,
    create_translator,
)

load_dotenv()
base_dir = os.path.dirname(os.path.abspath(__file__))

# ── Model ──────────────────────────────────────────────────────────────────────
model = ChatOpenAI(
    model="deepseek-chat",
    base_url=os.getenv("DEEPSEEK_BASE_URL"),
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    temperature=0.0,
)

# ── Agent assembly ─────────────────────────────────────────────────────────────
agent = create_deep_agent(
    model=model,
    memory=["./AGENTS.md"],
    skills=["./skills/"],
    tools=[
        execute_read_query,
        get_graph_schema,
        think_tool,
        list_entities,
    ],
    subagents=[
        create_translator(model),
        create_judge(model),
        create_refiner(model),
        create_answer(model),
    ],
    middleware=[EnforceRefineLimit()],
    backend=FilesystemBackend(root_dir=base_dir),
)

# ── CLI ───────────────────────────────────────────────────────────────────────
def main() -> None:
    """Entry point: print graph structure or run interactive CLI."""
    if "--graph" in sys.argv:
        print(agent.get_graph().draw_mermaid())
        return

    if len(sys.argv) > 1 and sys.argv[1] != "--graph":
        question = " ".join(sys.argv[1:])
        result = agent.invoke({"messages": [{"role": "user", "content": question}]})
        print(result)
        return

    print(agent.get_graph().draw_mermaid())
    print("\n\nMarvel Universe Agent ready.")
    print("Pass a question as argument, or deploy via `langgraph dev`.")


if __name__ == "__main__":
    main()
