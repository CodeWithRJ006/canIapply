from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.config import settings
from app.llm.types import ChatTurn, Message, ToolSpec

T = TypeVar("T", bound=BaseModel)


class LLMClient(Protocol):
    def complete_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        prompt_version: str,
        system: str | None = None,
        cache: bool = True,
    ) -> T: ...

    def complete_text(
        self,
        prompt: str,
        *,
        prompt_version: str,
        system: str | None = None,
        cache: bool = True,
    ) -> str: ...

    def chat_with_tools(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        prompt_version: str,
    ) -> ChatTurn: ...


def get_llm() -> LLMClient:
    provider = settings.LLM_PROVIDER
    if provider == "gemini":
        from app.llm.gemini import GeminiClient

        return GeminiClient()
    elif provider == "fake":
        from app.llm.fake import FakeLLM

        return FakeLLM()
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
