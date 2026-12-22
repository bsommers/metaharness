"""vLLM tool-call parser plugin for Qwen2.5-Coder (registered as ``qwen25_coder``).

Qwen2.5-Coder often ignores the ``<tool_call>`` instruction in its chat template
and emits bare JSON, a ```json fence, a ``<tools>`` wrapper, or a JSON list.
The stock ``hermes`` parser only understands ``<tool_call>`` tags, so those
replies reach clients as plain text with empty ``tool_calls``.

Load with:
  --tool-parser-plugin /plugins/qwen25_coder_tool_parser.py
  --tool-call-parser qwen25_coder

The parsing functions below have no vLLM dependency so they run in offline tests.
In streaming mode each tool call is sent whole once its JSON object is complete.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

# A tool-call region may start at the beginning of the text or of a line.
_OPENERS = ("<tool_call>", "<tools>", "```json", "```", "[", "{")
_SKIP_TOKENS = ("<tool_call>", "</tool_call>", "<tools>", "</tools>", "```json", "```")
_NAME_RE = re.compile(r'\{\s*"name"\s*:\s*"([^"\\]*)"')
_DECODER = json.JSONDecoder()


@dataclass
class ParsedCall:
    name: str
    arguments: str  # JSON object text, as OpenAI clients expect


@dataclass
class ParseResult:
    content_end: int  # text[:content_end] is plain content
    calls: list[ParsedCall]
    pending: bool  # region could still become (more) tool calls


def _line_starts(text: str) -> list[int]:
    starts = [0]
    starts.extend(i + 1 for i, ch in enumerate(text) if ch == "\n")
    return starts


def _skip_noise(text: str, pos: int) -> int:
    """Skip whitespace, commas, list brackets and wrapper tags/fences."""
    while pos < len(text):
        if text[pos] in " \t\r\n,[]":
            pos += 1
            continue
        if _is_partial_prefix(text[pos:]):
            return pos
        for tok in _SKIP_TOKENS:
            if text.startswith(tok, pos):
                pos += len(tok)
                break
        else:
            return pos
    return pos


def _is_partial_prefix(fragment: str) -> bool:
    """True if ``fragment`` could still grow into a tool-call opener."""
    if not fragment:
        return False
    for tok in _SKIP_TOKENS:
        if len(fragment) < len(tok) and tok.startswith(fragment):
            return True
    return False


def _parse_region(
    text: str, start: int, tool_names: set[str] | None
) -> tuple[list[ParsedCall], bool, bool]:
    """Parse tool-call objects from ``text[start:]``.

    Returns (calls, pending, valid). ``valid`` is False once the region is
    known not to be tool calls; ``pending`` means more input may extend it.
    """
    calls: list[ParsedCall] = []
    pos = _skip_noise(text, start)
    while True:
        if pos >= len(text):
            return calls, True, True
        rest = text[pos:]
        if _is_partial_prefix(rest):
            return calls, True, True
        if text[pos] != "{":
            return calls, False, bool(calls)
        m = _NAME_RE.match(text, pos)
        if m is None:
            # Could still be '{', '{ "na', ... before the name is complete.
            probe = re.sub(r"\s+", "", rest)
            if '{"name":"'.startswith(probe) or probe.startswith('{"name":"'):
                return calls, True, True
            return calls, False, bool(calls)
        if tool_names is not None and m.group(1) not in tool_names:
            return calls, False, bool(calls)
        try:
            obj, end = _DECODER.raw_decode(text, pos)
        except json.JSONDecodeError:
            return calls, True, True
        if not isinstance(obj, dict) or "name" not in obj:
            return calls, False, bool(calls)
        args: Any = obj.get("arguments", obj.get("parameters", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                return calls, False, bool(calls)
        if not isinstance(args, dict):
            return calls, False, bool(calls)
        calls.append(ParsedCall(str(obj["name"]), json.dumps(args, ensure_ascii=False)))
        pos = _skip_noise(text, end)


def parse_tool_calls(
    text: str, tool_names: set[str] | None = None, final: bool = True
) -> ParseResult:
    """Find the first tool-call region in ``text`` (at a line start).

    With ``final=False`` (mid-stream) a region that may still become a tool
    call holds back the content from its line onward.
    """
    for ls in _line_starts(text):
        p = ls
        while p < len(text) and text[p] in " \t":
            p += 1
        rest = text[p:]
        if not rest:
            continue
        if not (rest.startswith(_OPENERS) or _is_partial_prefix(rest)):
            continue
        calls, pending, valid = _parse_region(text, p, tool_names)
        if calls or (pending and valid and not final):
            return ParseResult(content_end=ls, calls=calls, pending=pending)
    return ParseResult(content_end=len(text), calls=[], pending=False)


def tool_names_from_request(request: Any) -> set[str] | None:
    tools = getattr(request, "tools", None) or []
    names = set()
    for tool in tools:
        fn = getattr(tool, "function", None)
        name = getattr(fn, "name", None) if fn is not None else getattr(tool, "name", None)
        if name:
            names.add(name)
    return names or None


try:
    from vllm.entrypoints.chat_utils import make_tool_call_id
    from vllm.entrypoints.openai.engine.protocol import (
        DeltaFunctionCall,
        DeltaMessage,
        DeltaToolCall,
        ExtractedToolCallInformation,
        FunctionCall,
        ToolCall,
    )
    from vllm.tool_parsers.abstract_tool_parser import ToolParserManager
    from vllm.tool_parsers.hermes_tool_parser import Hermes2ProToolParser
except ImportError:  # offline tests: parsing helpers only
    Hermes2ProToolParser = None  # type: ignore[assignment,misc]

if Hermes2ProToolParser is not None:

    @ToolParserManager.register_module("qwen25_coder")
    class Qwen25CoderToolParser(Hermes2ProToolParser):  # type: ignore[misc,valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._sent_content_idx = 0
            # vLLM never flushes held-back parser content, so the end-of-turn
            # token in the last delta is the only signal to release it.
            vocab = self.model_tokenizer.get_vocab()
            self._stop_ids = {vocab[t] for t in ("<|im_end|>", "<|endoftext|>") if t in vocab}
            eos = getattr(self.model_tokenizer, "eos_token_id", None)
            if eos is not None:
                self._stop_ids.add(eos)

        def extract_tool_calls(self, model_output: str, request: Any) -> Any:
            result = parse_tool_calls(model_output, tool_names_from_request(request))
            if not result.calls:
                return ExtractedToolCallInformation(
                    tools_called=False, tool_calls=[], content=model_output
                )
            content = model_output[: result.content_end].strip()
            return ExtractedToolCallInformation(
                tools_called=True,
                tool_calls=[
                    ToolCall(
                        type="function",
                        function=FunctionCall(name=c.name, arguments=c.arguments),
                    )
                    for c in result.calls
                ],
                content=content or None,
            )

        def extract_tool_calls_streaming(
            self,
            previous_text: str,
            current_text: str,
            delta_text: str,
            previous_token_ids: Sequence[int],
            current_token_ids: Sequence[int],
            delta_token_ids: Sequence[int],
            request: Any,
        ) -> Any:
            final = any(t in self._stop_ids for t in delta_token_ids)
            result = parse_tool_calls(current_text, tool_names_from_request(request), final)
            content = None
            if result.content_end > self._sent_content_idx:
                content = current_text[self._sent_content_idx : result.content_end]
                self._sent_content_idx = result.content_end
            deltas = []
            for i in range(len(self.prev_tool_call_arr), len(result.calls)):
                call = result.calls[i]
                self.prev_tool_call_arr.append({"name": call.name, "arguments": call.arguments})
                self.streamed_args_for_tool.append(call.arguments)
                deltas.append(
                    DeltaToolCall(
                        index=i,
                        type="function",
                        id=make_tool_call_id(),
                        function=DeltaFunctionCall(
                            name=call.name, arguments=call.arguments
                        ).model_dump(exclude_none=True),
                    )
                )
            if content or deltas:
                return DeltaMessage(content=content, tool_calls=deltas)
            return None
