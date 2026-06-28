"""Custom middleware for the Marvel Universe Agent.

Provides tool-call interception to enforce pipeline constraints
like the refiner-agent 3-call limit.
"""

from langchain.agents.middleware.types import AgentMiddleware, AgentState
from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.runtime import Runtime


class EnforceRefineLimit(AgentMiddleware):
    """限制 refiner-agent 最多被调用 3 次（代码级硬限制）。

    在 before_agent 中重置计数器，在 wrap_tool_call / awrap_tool_call 中拦截并计数。
    第 4 次调用返回 error ToolMessage，LLM 看到后即停止进一步修正。
    计数器是 Python int（middleware 实例字段），LLM 无法绕过。
    """

    state_schema = AgentState

    def __init__(self) -> None:
        super().__init__()
        self._count = 0

    def before_agent(
        self,
        state: AgentState,
        runtime: Runtime,
    ) -> dict | None:
        """每次 run 开始时重置计数器。"""
        self._count = 0
        return None

    # ── 核心逻辑（sync / async 共用） ──────────────────────────────────────

    def _should_block(self, request: ToolCallRequest) -> ToolMessage | None:
        """检查是否需要拦截此工具调用。

        返回 ToolMessage（拦截）或 None（放行）。
        """
        if request.tool_call.get("name") != "task":
            return None

        args = request.tool_call.get("args", {})
        subagent_type = args.get("subagent_type", "")
        if "refiner" not in subagent_type:
            return None

        self._count += 1

        if self._count > 3:
            return ToolMessage(
                content=(
                    "已达最大修正次数限制（3 次）。"
                    "数据库中可能不存在相关数据，请停止修正，直接告知用户无法回答。"
                ),
                tool_call_id=request.tool_call["id"],
                name="task",
                status="error",
            )

        return None

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler,
    ) -> ToolMessage:
        """同步拦截 task 工具调用，计数 refiner-agent 的调用次数。"""
        blocked = self._should_block(request)
        if blocked is not None:
            return blocked
        return handler(request)

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler,
    ) -> ToolMessage:
        """异步拦截 task 工具调用，计数 refiner-agent 的调用次数。"""
        blocked = self._should_block(request)
        if blocked is not None:
            return blocked
        return await handler(request)
