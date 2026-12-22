"""LangGraph state definitions."""
from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    task: str
    messages: Annotated[list[AnyMessage], add_messages]
    plan: list[str]                        # steps produced by lead
    current_step: int
    step_result: str                       # latest worker output for current step
    feedback: str                          # lead guidance from the last RETRY; cleared on NEXT
    history: list[str]                     # "step -> result" for steps the lead accepted
    artifacts: dict[str, str]              # path -> content produced in sandbox
    iterations: int                        # execute/inspect cycles used so far
    status: str                            # "running" | "done" | "failed" | "degraded"
    route: str                             # "direct" (worker only) | "full" (lead plans/inspects)
    final_answer: str
