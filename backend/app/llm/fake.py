import json
import re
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
        return self._get_default_response(prompt_version, prompt)

    def _get_default_response(self, prompt_version: str, prompt: str) -> Any:
        if prompt_version == "fit.profile.v1":
            from app.fit.schema import (
                CandidateFactInt,
                CandidateFactStr,
                CandidateProfileOut,
                CandidateSkill,
            )

            if "dropped" in prompt.lower() or "second posting" in prompt.lower():
                return CandidateProfileOut(
                    grad_year=CandidateFactInt(value=2024, resume_quote="graduated 2024"),
                    degree=CandidateFactStr(
                        value="Doctor of Philosophy in Quantum Computing",
                        resume_quote="fictitious quantum computing degree 2099",
                    ),
                    city=CandidateFactStr(value="Bengaluru", resume_quote="Bengaluru"),
                    skills=[CandidateSkill(name="Python", resume_quote="Python")],
                )

            return CandidateProfileOut(
                grad_year=CandidateFactInt(value=2019, resume_quote="graduated 2019"),
                degree=CandidateFactStr(
                    value="Bachelor of Technology in Computer Science",
                    resume_quote="Bachelor of Technology in Computer Science",
                ),
                city=CandidateFactStr(value="Bengaluru", resume_quote="Bengaluru"),
                skills=[
                    CandidateSkill(name="Python", resume_quote="Python"),
                    CandidateSkill(name="PostgreSQL", resume_quote="PostgreSQL"),
                    CandidateSkill(name="FastAPI", resume_quote="FastAPI"),
                    CandidateSkill(name="Docker", resume_quote="Docker"),
                    CandidateSkill(name="Redis", resume_quote="Redis"),
                ],
            )

        elif prompt_version == "fit.reqs.v1":
            from app.fit.schema import PostingRequirementItem, PostingRequirementsOut

            return PostingRequirementsOut(
                requirements=[
                    PostingRequirementItem(
                        type="location",
                        value="Bengaluru",
                        importance="required",
                        posting_quote="Bengaluru, India",
                    ),
                    PostingRequirementItem(
                        type="degree",
                        value="Bachelor of Science or Technology in Computer Science",
                        importance="required",
                        posting_quote=(
                            "Bachelor of Science or Technology in Computer Science "
                            "or related field required."
                        ),
                    ),
                    PostingRequirementItem(
                        type="skill",
                        value="Python",
                        importance="required",
                        posting_quote=(
                            "Strong proficiency in Python, PostgreSQL, and "
                            "RESTful API architecture."
                        ),
                    ),
                    PostingRequirementItem(
                        type="skill",
                        value="PostgreSQL",
                        importance="required",
                        posting_quote=(
                            "Strong proficiency in Python, PostgreSQL, and "
                            "RESTful API architecture."
                        ),
                    ),
                    PostingRequirementItem(
                        type="skill",
                        value="Redis",
                        importance="preferred",
                        posting_quote=(
                            "Preferred: Experience with Redis, Docker, and "
                            "Kubernetes deployment workflows."
                        ),
                    ),
                ]
            )

        elif prompt_version == "fit.summary.v1":
            return (
                "Eligible: Location (Bengaluru) and degree requirements verified. "
                "Required skills evidenced with verified quotes."
            )

        elif prompt_version == "agent.v1":
            from app.llm.types import ToolCall

            if "preference" in prompt.lower() or "only bengaluru" in prompt.lower():
                if "tool_result" in prompt.lower() or "function" in prompt.lower():
                    return "Understood! Saved your preference: only Bengaluru jobs."
                return ToolCall(
                    id="call_pref",
                    name="set_preference",
                    arguments={"key": "city", "value": "Bengaluru"},
                )

            if "tool_result" in prompt.lower() or "function" in prompt.lower():
                return (
                    "I found relevant roles in Bengaluru matching your criteria. "
                    "Job #1 is a strong match."
                )
            return ToolCall(
                id="call_search",
                name="search_jobs",
                arguments={"query": "backend", "city": "Bengaluru"},
            )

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

        matched: Any = None
        matchers = self.registry.get(prompt_version, [])
        for matcher, resp in matchers:
            if matcher(last_content):
                if callable(resp):
                    matched = resp(last_content)
                elif isinstance(resp, list):
                    matched = resp.pop(0) if resp else None
                    if callable(matched):
                        matched = matched(last_content)
                else:
                    matched = resp
                break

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

        has_tool_message = any(m.role == "tool" for m in messages)
        user_msgs = [m.content for m in messages if m.role == "user"]
        last_user_msg = user_msgs[-1] if user_msgs else ""
        if "only bengaluru" in last_user_msg.lower() or "preference" in last_user_msg.lower():
            if has_tool_message:
                return ChatTurn(
                    text="Understood! Saved your preference: only Bengaluru jobs.",
                    tool_calls=[],
                    usage=Usage(input_tokens=10, output_tokens=10),
                )
            return ChatTurn(
                tool_calls=[
                    ToolCall(
                        id="call_pref",
                        name="set_preference",
                        arguments={"key": "city", "value": "Bengaluru"},
                    )
                ],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        if has_tool_message:
            first_jid = 1
            tool_msg = next((m.content for m in messages if m.role == "tool"), "")
            m_jid = re.search(r'"(?:job_)?id":\s*(\d+)', tool_msg)
            if m_jid:
                first_jid = int(m_jid.group(1))
            return ChatTurn(
                text=(
                    f"I found relevant roles in Bengaluru matching your criteria. "
                    f"Job #{first_jid} is a strong match."
                ),
                tool_calls=[],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        return ChatTurn(
            tool_calls=[
                ToolCall(
                    id="call_search",
                    name="search_jobs",
                    arguments={"query": "backend", "city": "Bengaluru"},
                )
            ],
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
