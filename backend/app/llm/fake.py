import json
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from app.db import SessionLocal
from app.llm.budget import check_and_increment_daily_budget
from app.llm.client import LLMClient
from app.llm.structured import execute_structured_call
from app.llm.types import ChatTurn, Message, ToolCall, ToolSpec, Usage

T = TypeVar("T", bound=BaseModel)


class FakeLLM(LLMClient):
    def __init__(self, check_budget: bool = False) -> None:
        self.check_budget = check_budget
        self.registry: dict[str, list[tuple[Callable[[str], bool], Any]]] = {}
        self.call_history: list[dict[str, Any]] = []

    def register(
        self,
        prompt_version: str,
        matcher: Callable[[str], bool],
        response: Any,
    ) -> None:
        if prompt_version not in self.registry:
            self.registry[prompt_version] = []
        self.registry[prompt_version].append((matcher, response))

    def _get_registered_response(self, prompt_version: str, prompt: str) -> Any:
        matchers = self.registry.get(prompt_version, [])
        for matcher, resp in matchers:
            if matcher(prompt):
                if callable(resp):
                    return resp(prompt)
                if isinstance(resp, list):
                    # Sequence of responses
                    if resp:
                        item = resp.pop(0)
                        return item(prompt) if callable(item) else item
                return resp
        return None

    def complete_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        prompt_version: str,
        system: str | None = None,
        cache: bool = True,
    ) -> T:
        def _call_provider(p: str, s: type[T], system: str | None = None) -> tuple[Any, Usage]:
            self.call_history.append(
                {"type": "structured", "prompt": p, "prompt_version": prompt_version}
            )

            # Check daily budget if enabled
            if self.check_budget:
                with SessionLocal() as db:
                    check_and_increment_daily_budget(db)

            matched = self._get_registered_response(prompt_version, p)
            if matched is not None:
                return matched, Usage(input_tokens=10, output_tokens=10)

            # Default fallback response for schema
            default_inst = self._generate_default_instance(s)
            return default_inst, Usage(input_tokens=10, output_tokens=10)

        return execute_structured_call(
            call_provider_fn=_call_provider,
            prompt=prompt,
            schema=schema,
            provider="fake",
            model="fake-model",
            prompt_version=prompt_version,
            system=system,
            cache=cache,
        )

    def complete_text(
        self,
        prompt: str,
        *,
        prompt_version: str,
        system: str | None = None,
        cache: bool = True,
    ) -> str:
        self.call_history.append(
            {"type": "text", "prompt": prompt, "prompt_version": prompt_version}
        )

        if self.check_budget:
            with SessionLocal() as db:
                check_and_increment_daily_budget(db)

        matched = self._get_registered_response(prompt_version, prompt)
        if matched is not None:
            return str(matched)
        return "Fake completion text"

    def chat_with_tools(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        prompt_version: str,
    ) -> ChatTurn:
        last_content = messages[-1].content if messages else ""
        self.call_history.append(
            {
                "type": "chat_with_tools",
                "messages": messages,
                "tools": tools,
                "prompt_version": prompt_version,
            }
        )

        matched = self._get_registered_response(prompt_version, last_content)
        if isinstance(matched, ChatTurn):
            return matched
        elif isinstance(matched, ToolCall):
            return ChatTurn(tool_calls=[matched], usage=Usage(input_tokens=10, output_tokens=10))
        elif isinstance(matched, list) and all(isinstance(tc, ToolCall) for tc in matched):
            return ChatTurn(tool_calls=matched, usage=Usage(input_tokens=10, output_tokens=10))
        elif isinstance(matched, str):
            return ChatTurn(
                text=matched, tool_calls=[], usage=Usage(input_tokens=10, output_tokens=10)
            )
        elif isinstance(matched, dict):
            return ChatTurn(
                text=json.dumps(matched),
                tool_calls=[],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        return ChatTurn(
            text="Default fake chat turn",
            tool_calls=[],
            usage=Usage(input_tokens=10, output_tokens=10),
        )

    def _generate_default_instance(self, schema: type[T]) -> T:
        fields = schema.model_fields
        dummy_data: dict[str, Any] = {}
        for name, field in fields.items():
            if field.default is not None and field.default is not ...:
                dummy_data[name] = field.default
            elif field.default_factory is not None:
                dummy_data[name] = field.default_factory()  # type: ignore[call-arg]
            elif field.is_required() is False:
                dummy_data[name] = None
            elif field.annotation is int:
                dummy_data[name] = 0
            elif field.annotation is float:
                dummy_data[name] = 0.0
            elif field.annotation is bool:
                dummy_data[name] = False
            elif field.annotation is list or getattr(field.annotation, "__origin__", None) is list:
                dummy_data[name] = []
            elif field.annotation is dict or getattr(field.annotation, "__origin__", None) is dict:
                dummy_data[name] = {}
            else:
                dummy_data[name] = "dummy"
        return schema.model_validate(dummy_data)
