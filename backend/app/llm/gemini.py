import time
from collections.abc import Callable
from typing import Any, TypeVar

import structlog
from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.llm.budget import check_and_increment_daily_budget
from app.llm.client import LLMClient
from app.llm.structured import execute_structured_call
from app.llm.types import ChatTurn, Message, ToolCall, ToolSpec, Usage

logger = structlog.get_logger()
T = TypeVar("T", bound=BaseModel)


class TokenBucketLimiter:
    """Token-bucket rate limiter with injectable clock."""

    def __init__(
        self,
        rpm: int,
        clock_fn: Callable[[], float] = time.time,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rpm = rpm
        self.rate = rpm / 60.0  # tokens per second
        self.capacity = float(rpm)
        self.tokens = float(rpm)
        self.clock_fn = clock_fn
        self.sleep_fn = sleep_fn
        self.last_update = clock_fn()

    def acquire(self) -> None:
        now = self.clock_fn()
        elapsed = now - self.last_update
        self.last_update = now
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

        if self.tokens < 1.0:
            required = 1.0 - self.tokens
            wait_time = required / self.rate
            self.sleep_fn(wait_time)
            self.tokens = 0.0
            self.last_update = self.clock_fn()
        else:
            self.tokens -= 1.0


class GeminiClient(LLMClient):
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        rpm: int | None = None,
        limiter: TokenBucketLimiter | None = None,
    ) -> None:
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.LLM_MODEL
        self.client = genai.Client(api_key=self.api_key)
        self.limiter = limiter or TokenBucketLimiter(rpm or settings.LLM_RPM)

    def _call_with_retries(self, api_fn: Callable[[], Any], max_retries: int = 3) -> Any:
        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            self.limiter.acquire()
            try:
                return api_fn()
            except Exception as exc:
                last_exc = exc
                err_str = str(exc).lower()
                # Retry on 429 / RESOURCE_EXHAUSTED or 5xx
                is_rate_limit = "429" in err_str or "resource_exhausted" in err_str
                is_server_error = any(code in err_str for code in ["500", "502", "503", "504"])

                if not (is_rate_limit or is_server_error) or attempt == max_retries:
                    raise

                wait_time = (2**attempt) * 1.0
                time.sleep(wait_time)

        if last_exc:
            raise last_exc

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
            # Atomic daily budget check
            with SessionLocal() as db:
                check_and_increment_daily_budget(db)

            config = types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_json_schema=s.model_json_schema(),
                system_instruction=system,
            )

            def _call() -> Any:
                return self.client.models.generate_content(
                    model=self.model,
                    contents=p,
                    config=config,
                )

            resp = self._call_with_retries(_call)

            in_tokens = 0
            out_tokens = 0
            if hasattr(resp, "usage_metadata") and resp.usage_metadata is not None:
                in_tokens = resp.usage_metadata.prompt_token_count or 0
                out_tokens = resp.usage_metadata.candidates_token_count or 0

            return resp.text, Usage(input_tokens=in_tokens, output_tokens=out_tokens)

        return execute_structured_call(
            call_provider_fn=_call_provider,
            prompt=prompt,
            schema=schema,
            provider="gemini",
            model=self.model,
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
        # Atomic daily budget check
        with SessionLocal() as db:
            check_and_increment_daily_budget(db)

        config = types.GenerateContentConfig(
            temperature=0.0,
            system_instruction=system,
        )

        def _call() -> Any:
            return self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )

        resp = self._call_with_retries(_call)
        return resp.text or ""

    def chat_with_tools(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        prompt_version: str,
    ) -> ChatTurn:
        with SessionLocal() as db:
            check_and_increment_daily_budget(db)

        # Build function declarations from ToolSpec
        function_declarations: list[dict[str, Any]] = []
        for t in tools:
            function_declarations.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                }
            )

        # Format messages for Gemini contents
        contents: list[types.Content] = []
        for m in messages:
            role = "model" if m.role == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=m.content)],
                )
            )

        tool_list: list[Any] | None = (
            [{"function_declarations": function_declarations}] if function_declarations else None
        )
        config = types.GenerateContentConfig(
            temperature=0.0,
            tools=tool_list,
        )

        def _call() -> Any:
            return self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )

        resp = self._call_with_retries(_call)

        tool_calls: list[ToolCall] = []
        text_content: str | None = None

        if resp.candidates and resp.candidates[0].content:
            for part in resp.candidates[0].content.parts:
                if part.function_call:
                    fc = part.function_call
                    tool_calls.append(
                        ToolCall(
                            id=fc.name,
                            name=fc.name,
                            arguments=fc.args if isinstance(fc.args, dict) else {},
                        )
                    )
                elif part.text:
                    text_content = part.text

        in_tokens = 0
        out_tokens = 0
        if hasattr(resp, "usage_metadata") and resp.usage_metadata is not None:
            in_tokens = resp.usage_metadata.prompt_token_count or 0
            out_tokens = resp.usage_metadata.candidates_token_count or 0

        return ChatTurn(
            text=text_content,
            tool_calls=tool_calls,
            usage=Usage(input_tokens=in_tokens, output_tokens=out_tokens),
        )
