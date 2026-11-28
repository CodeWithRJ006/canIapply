from dataclasses import dataclass, field
from typing import Any, Literal


class LLMError(Exception):
    """Base exception for LLM errors."""


class LLMOutputError(LLMError):
    """Raised when structured output cannot be parsed/validated after retry."""


class BudgetExceeded(LLMError):
    """Raised when the daily LLM call cap is reached."""


@dataclass
class Message:
    role: Literal["user", "assistant", "system", "tool"]
    content: str
    tool_call_id: str | None = None
    tool_name: str | None = None


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ChatTurn:
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
