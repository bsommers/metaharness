"""Offline tests for the Qwen2.5-Coder vLLM tool-parser plugin (parsing helpers only)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "infra" / "vllm" / "qwen25_coder_tool_parser.py"
_spec = importlib.util.spec_from_file_location("qwen25_coder_tool_parser", _PATH)
assert _spec is not None and _spec.loader is not None
parser = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = parser
_spec.loader.exec_module(parser)

TOOLS = {"bash", "read_file"}


def _calls(text: str, tools: set[str] | None = TOOLS) -> list[tuple[str, dict]]:
    result = parser.parse_tool_calls(text, tools)
    return [(c.name, json.loads(c.arguments)) for c in result.calls]


@pytest.mark.parametrize(
    "text",
    [
        '{"name": "bash", "arguments": {"command": "ls /tmp"}}',
        '<tool_call>\n{"name": "bash", "arguments": {"command": "ls /tmp"}}\n</tool_call>',
        '<tools>\n{"name": "bash", "arguments": {"command": "ls /tmp"}}\n</tools>',
        '```json\n{"name": "bash", "arguments": {"command": "ls /tmp"}}\n```',
        '[{"name": "bash", "arguments": {"command": "ls /tmp"}}]',
        '{"name": "bash", "arguments": "{\\"command\\": \\"ls /tmp\\"}"}',
        '{"name": "bash", "parameters": {"command": "ls /tmp"}}',
    ],
)
def test_single_call_formats(text: str) -> None:
    assert _calls(text) == [("bash", {"command": "ls /tmp"})]


def test_multiple_calls_and_leading_prose() -> None:
    text = (
        "I will look first.\n"
        '{"name": "bash", "arguments": {"command": "ls"}}\n'
        '{"name": "read_file", "arguments": {"path": "a.py"}}'
    )
    result = parser.parse_tool_calls(text, TOOLS)
    assert [c.name for c in result.calls] == ["bash", "read_file"]
    assert text[: result.content_end].strip() == "I will look first."


@pytest.mark.parametrize(
    "text",
    [
        "The answer is 55.",
        "```python\nprint(sum(range(11)))\n```",
        '```json\n{"a": 1}\n```',
        '{"name": "Bob", "age": 3}',
        "[1] see the docs",
        'Inline {"name": "bash"} mention is prose.',
    ],
)
def test_plain_content_is_not_a_call(text: str) -> None:
    result = parser.parse_tool_calls(text, TOOLS)
    assert result.calls == []
    assert result.content_end == len(text)


def test_unknown_tool_allowed_without_tool_list() -> None:
    assert _calls('{"name": "other", "arguments": {}}', None) == [("other", {})]


def test_streaming_prefixes_hold_back_then_complete() -> None:
    full = 'Sure.\n```json\n{"name": "bash", "arguments": {"command": "ls"}}\n```'
    sent_content = ""
    sent_calls = 0
    for i in range(1, len(full) + 1):
        result = parser.parse_tool_calls(full[:i], TOOLS, final=False)
        content = full[: result.content_end]
        assert content.startswith(sent_content), "content must only grow"
        sent_content = content
        assert len(result.calls) >= sent_calls
        sent_calls = len(result.calls)
    assert sent_content == "Sure.\n"
    assert sent_calls == 1


def test_streaming_flushes_when_region_turns_out_to_be_prose() -> None:
    assert parser.parse_tool_calls("``", TOOLS, final=False).content_end == 0
    assert parser.parse_tool_calls('{"na', TOOLS, final=False).content_end == 0
    text = '{"name": "Bob"}'
    assert parser.parse_tool_calls(text, TOOLS, final=False).content_end == len(text)


def test_final_releases_held_closing_fence() -> None:
    text = "```python\nprint(1)\n```"
    assert parser.parse_tool_calls(text, TOOLS, final=False).content_end < len(text)
    assert parser.parse_tool_calls(text, TOOLS, final=True).content_end == len(text)
