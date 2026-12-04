import json
import re
from collections.abc import Callable
from typing import Any, Literal, TypeVar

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

            # Extract real facts present in the provided resume body
            resume_body = prompt
            m_body = re.search(r"<RESUME_DATA>(.*?)</RESUME_DATA>", prompt, re.S | re.I)
            if m_body:
                resume_body = m_body.group(1)

            # Extract real facts present in the provided resume prompt
            known_skills = [
                "Python",
                "TypeScript",
                "JavaScript",
                "React",
                "FastAPI",
                "PostgreSQL",
                "Docker",
                "Kubernetes",
                "Redis",
                "AWS",
                "Go",
                "Java",
                "C++",
                "SQL",
                "Node.js",
                "Next.js",
                "Tailwind",
                "Git",
                "Linux",
            ]
            found_skills: list[CandidateSkill] = []
            for sk in known_skills:
                m_sk = re.search(rf"(?<![\w\+\#]){re.escape(sk)}(?![\w\+\#])", resume_body, re.I)
                if m_sk:
                    found_skills.append(CandidateSkill(name=sk, resume_quote=m_sk.group(0)))

            city_fact = CandidateFactStr(value=None, resume_quote=None)
            for c_name in (
                "Bengaluru",
                "Bangalore",
                "Pune",
                "Hyderabad",
                "Delhi/NCR",
                "Mumbai",
                "San Francisco",
                "New York",
                "London",
            ):
                m_c = re.search(re.escape(c_name), resume_body, re.I)
                if m_c:
                    city_fact = CandidateFactStr(
                        value="Bengaluru" if c_name.lower() == "bangalore" else c_name,
                        resume_quote=m_c.group(0),
                    )
                    break

            grad_fact = CandidateFactInt(value=None, resume_quote=None)
            m_grad = re.search(
                r"(?:graduated?|class of|batch|b\.?tech|b\.?e\.?|bachelor|master)"
                r"[^\n]{0,40}?\b(20\d\d)\b",
                resume_body,
                re.I,
            )
            if m_grad:
                grad_fact = CandidateFactInt(
                    value=int(m_grad.group(1)),
                    resume_quote=m_grad.group(0).strip(),
                )

            deg_fact = CandidateFactStr(value=None, resume_quote=None)
            m_deg = re.search(
                r"(Bachelor of [^\n,;]+|Master of [^\n,;]+|"
                r"B\.?Tech[^\n,;]*|M\.?Tech[^\n,;]*|B\.?S\.? in [^\n,;]+)",
                resume_body,
                re.I,
            )
            if m_deg:
                deg_fact = CandidateFactStr(
                    value=m_deg.group(1).strip(),
                    resume_quote=m_deg.group(1).strip(),
                )

            return CandidateProfileOut(
                grad_year=grad_fact,
                degree=deg_fact,
                city=city_fact,
                skills=found_skills,
            )

        elif prompt_version == "fit.reqs.v1":
            from app.fit.schema import PostingRequirementItem, PostingRequirementsOut

            posting_body = prompt
            m_pbody = re.search(r"<POSTING_DATA>(.*?)</POSTING_DATA>", prompt, re.S | re.I)
            if m_pbody:
                posting_body = m_pbody.group(1)

            reqs: list[PostingRequirementItem] = []

            # Location / Remote
            if re.search(r"\bremote\b", posting_body, re.I) and (
                "location: remote" in posting_body.lower()
            ):
                m_rem = re.search(r"[^\n]*\bremote\b[^\n]*", posting_body, re.I)
                reqs.append(
                    PostingRequirementItem(
                        type="remote",
                        value="true",
                        importance="required",
                        posting_quote=m_rem.group(0).strip() if m_rem else "Remote",
                    )
                )
            else:
                for c_name in (
                    "Bengaluru",
                    "Pune",
                    "Hyderabad",
                    "Delhi/NCR",
                    "San Francisco",
                    "New York",
                    "London",
                ):
                    m_c = re.search(rf"[^\n]*\b{re.escape(c_name)}\b[^\n]*", posting_body, re.I)
                    if m_c:
                        reqs.append(
                            PostingRequirementItem(
                                type="location",
                                value=c_name,
                                importance="required",
                                posting_quote=m_c.group(0).strip(),
                            )
                        )
                        break

            # Degree
            m_deg = re.search(
                r"[^\n]*(?:Bachelor|Master|B\.?Tech|Computer Science)[^\n]*",
                posting_body,
                re.I,
            )
            if m_deg:
                reqs.append(
                    PostingRequirementItem(
                        type="degree",
                        value="Bachelor of Science or Technology in Computer Science",
                        importance="required",
                        posting_quote=m_deg.group(0).strip(),
                    )
                )

            # Grad year if explicitly stated in posting
            m_gy = re.search(
                r"[^\n]*\b(202[4-9])\s*(?:grad|batch|graduate)[^\n]*", posting_body, re.I
            )
            if m_gy:
                reqs.append(
                    PostingRequirementItem(
                        type="grad_year",
                        value=m_gy.group(1),
                        importance="required",
                        posting_quote=m_gy.group(0).strip(),
                    )
                )

            # Skills
            for sk in (
                "Python",
                "PostgreSQL",
                "TypeScript",
                "React",
                "FastAPI",
                "Docker",
                "Kubernetes",
                "Redis",
                "AWS",
            ):
                m_sk = re.search(rf"[^\n]*\b{re.escape(sk)}\b[^\n]*", posting_body, re.I)
                if m_sk:
                    line = m_sk.group(0).strip()
                    imp: Literal["required", "preferred"] = (
                        "preferred" if "preferred" in line.lower() else "required"
                    )
                    reqs.append(
                        PostingRequirementItem(
                            type="skill",
                            value=sk,
                            importance=imp,
                            posting_quote=line,
                        )
                    )

            return PostingRequirementsOut(requirements=reqs)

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
        lower_msg = last_user_msg.lower()

        # 1. Inspect active preferences
        if ("what" in lower_msg or "show" in lower_msg or "list" in lower_msg) and (
            "preference" in lower_msg or "filter" in lower_msg
        ):
            sys_msg = next((m.content for m in messages if m.role == "system"), "")
            return ChatTurn(
                text=(
                    f"Here are your currently active session preferences from context: "
                    f"{sys_msg.splitlines()[-1] if sys_msg else 'None set.'}"
                ),
                tool_calls=[],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        # 2. Set preference (e.g. "only Bengaluru", "only Pune", "prefer remote")
        if "only " in lower_msg or "set preference" in lower_msg or "prefer " in lower_msg:
            if has_tool_message:
                return ChatTurn(
                    text=f"Understood! Saved your preference ({last_user_msg}).",
                    tool_calls=[],
                    usage=Usage(input_tokens=10, output_tokens=10),
                )
            pref_key = "city"
            pref_val: Any = "Bengaluru"
            for city_cand in (
                "Bengaluru",
                "Pune",
                "Hyderabad",
                "Delhi/NCR",
                "San Francisco",
                "New York",
                "London",
                "Stockholm",
            ):
                if city_cand.lower() in lower_msg:
                    pref_val = city_cand
                    break
            if "remote" in lower_msg:
                pref_key = "remote"
                pref_val = True
            return ChatTurn(
                tool_calls=[
                    ToolCall(
                        id="call_pref",
                        name="set_preference",
                        arguments={"key": pref_key, "value": pref_val},
                    )
                ],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        # 3. Check fit for a specific job (#id)
        m_job_ref = re.search(r"#(\d+)|\bjob\s+(\d+)\b", lower_msg)
        if ("fit" in lower_msg or "eligible" in lower_msg or "qualify" in lower_msg) and m_job_ref:
            target_jid = int(m_job_ref.group(1) or m_job_ref.group(2))
            if has_tool_message:
                tool_msg = next((m.content for m in reversed(messages) if m.role == "tool"), "{}")
                try:
                    tdata = json.loads(tool_msg)
                except Exception:
                    tdata = {}
                if "error" in tdata:
                    return ChatTurn(
                        text=f"Could not check fit for Job #{target_jid}: {tdata['error']}",
                        tool_calls=[],
                        usage=Usage(input_tokens=10, output_tokens=10),
                    )
                verdict = tdata.get("verdict", "unknown")
                return ChatTurn(
                    text=f"Fit check for Job #{target_jid}: verdict is **{verdict}**.",
                    tool_calls=[],
                    usage=Usage(input_tokens=10, output_tokens=10),
                )
            return ChatTurn(
                tool_calls=[
                    ToolCall(
                        id="call_fit",
                        name="check_fit",
                        arguments={"job_id": target_jid},
                    )
                ],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        # 4. General job search
        if has_tool_message:
            tool_msg = next((m.content for m in reversed(messages) if m.role == "tool"), "{}")
            try:
                tdata = json.loads(tool_msg)
                hits = tdata.get("hits", [])
            except Exception:
                hits = []
            if not hits:
                return ChatTurn(
                    text=(
                        "I searched the live index with your filters, "
                        "but no matching open roles were found. Try broadening the city or query."
                    ),
                    tool_calls=[],
                    usage=Usage(input_tokens=10, output_tokens=10),
                )
            lines = []
            for h in hits[:3]:
                jid = h.get("job_id") or h.get("id")
                title = h.get("title", "Role")
                company = h.get("company", "")
                city = h.get("city") or ("Remote" if h.get("is_remote") else "Location unstated")
                lines.append(f"- Job #{jid}: {title} at {company} ({city})")
            return ChatTurn(
                text="Here are the top matching roles from the index:\n" + "\n".join(lines),
                tool_calls=[],
                usage=Usage(input_tokens=10, output_tokens=10),
            )

        search_args: dict[str, Any] = {"query": last_user_msg or "engineer"}
        for city_cand in (
            "Bengaluru",
            "Pune",
            "Hyderabad",
            "Delhi/NCR",
            "San Francisco",
            "New York",
            "London",
            "Stockholm",
        ):
            if city_cand.lower() in lower_msg:
                search_args["city"] = city_cand
                break
        if "remote" in lower_msg:
            search_args["remote"] = True

        return ChatTurn(
            tool_calls=[
                ToolCall(
                    id="call_search",
                    name="search_jobs",
                    arguments=search_args,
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
