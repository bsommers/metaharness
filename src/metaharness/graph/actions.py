"""Pydantic v2 action schemas for worker tool calls and lead verdicts."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolName(str, Enum):
    run_shell = "run_shell"
    write_file = "write_file"
    read_file = "read_file"
    list_files = "list_files"
    search_knowledge = "search_knowledge"


InspectVerdict = Literal["DONE", "NEXT", "RETRY", "FAILED"]


class RunShellArgs(BaseModel):
    cmd: str
    timeout_s: int = 60


class WriteFileArgs(BaseModel):
    path: str
    content: str


class ReadFileArgs(BaseModel):
    path: str


class ListFilesArgs(BaseModel):
    pattern: str | None = None


class SearchKnowledgeArgs(BaseModel):
    query: str
    k: int | None = None


ARG_MODELS: dict[ToolName, type[BaseModel]] = {
    ToolName.run_shell: RunShellArgs,
    ToolName.write_file: WriteFileArgs,
    ToolName.read_file: ReadFileArgs,
    ToolName.list_files: ListFilesArgs,
    ToolName.search_knowledge: SearchKnowledgeArgs,
}


class Action(BaseModel):
    tool: ToolName
    args: dict[str, Any] = Field(default_factory=dict)

    def validated_args(self) -> dict[str, Any]:
        """Validate args against the tool's schema; returns clean kwargs."""
        return ARG_MODELS[self.tool](**self.args).model_dump(exclude_none=True)


class PlanSteps(BaseModel):
    steps: list[str]
