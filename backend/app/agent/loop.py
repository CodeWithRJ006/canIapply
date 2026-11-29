import json
import time
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompts import AGENT_PROMPT_VERSION, build_agent_system_prompt
from app.agent.tools import TOOL_SPECS, AgentContext, execute_tool
from app.llm.client import LLMClient, get_llm
from app.llm.types import ChatTurn, Message
from app.models import ChatMessage, ChatMessageRole
from app.models import Session as SessionModel

logger = structlog.get_logger()
MAX_TOOL_STEPS = 5


@dataclass
class AgentStep:
    tool: str
    args: dict[str, Any]
    result_summary: str
    latency_ms: int
    error: str | None = None


class AgentReply(BaseModel):
    message: str
    cited_job_ids: list[int] = Field(default_factory=list)


def parse_agent_reply(text: str | None) -> AgentReply:
    """Parses model text into a structured AgentReply."""
    if not text:
        return AgentReply(message="", cited_job_ids=[])

    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            # Ensure cited_job_ids is a list of ints
            raw_ids = data.get("cited_job_ids", [])
            valid_ids: list[int] = []
            if isinstance(raw_ids, list):
                for item in raw_ids:
                    try:
                        valid_ids.append(int(item))
                    except (ValueError, TypeError):
                        pass
            msg_str = str(data.get("message", ""))
            if not valid_ids:
                import re

                valid_ids = [int(n) for n in re.findall(r"#(\d+)", msg_str)]
            return AgentReply(
                message=msg_str,
                cited_job_ids=valid_ids,
            )
    except Exception:
        pass

    import re

    regex_ids = [int(n) for n in re.findall(r"#(\d+)", text)]
    return AgentReply(message=text, cited_job_ids=regex_ids)


def run_agent_loop(
    message: str,
    session: SessionModel,
    db: Session,
    resume_text: str | None = None,
    llm: LLMClient | None = None,
) -> tuple[AgentReply, list[AgentStep]]:
    """Runs the multi-step agent loop with tool execution, step cap, and grounding verification."""
    if llm is None:
        llm = get_llm()

    observed_job_ids: set[int] = set()
    steps: list[AgentStep] = []
    context = AgentContext(
        db=db,
        session_model=session,
        resume_text=resume_text,
        llm=llm,
        observed_job_ids=observed_job_ids,
    )

    system_prompt = build_agent_system_prompt(session.preferences or {})
    messages: list[Message] = [Message(role="system", content=system_prompt)]

    # Load recent conversation history (last 10 messages for context)
    recent_db_messages = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        )
        .scalars()
        .all()
    )

    for m in recent_db_messages[-10:]:
        role: Literal["user", "assistant"] = (
            "assistant" if m.role == ChatMessageRole.assistant else "user"
        )
        messages.append(Message(role=role, content=m.content))

    # Add the current user turn
    messages.append(Message(role="user", content=message))

    # Multi-turn execution loop (up to MAX_TOOL_STEPS tool invocations)
    step_count = 0
    final_turn: ChatTurn | None = None

    while step_count < MAX_TOOL_STEPS:
        turn = llm.chat_with_tools(
            messages=messages,
            tools=TOOL_SPECS,
            prompt_version=AGENT_PROMPT_VERSION,
        )

        if not turn.tool_calls:
            final_turn = turn
            break

        # Process tool calls emitted by the model
        for tc in turn.tool_calls:
            if step_count >= MAX_TOOL_STEPS:
                break

            start_t = time.perf_counter()
            err_msg: str | None = None
            try:
                tool_res, summary = execute_tool(tc.name, tc.arguments, context)
            except ValidationError as ve:
                err_msg = f"Invalid arguments for {tc.name}: {ve}"
                tool_res = {"error": err_msg}
                summary = f"Argument validation failed for {tc.name}."
            except Exception as exc:
                err_msg = str(exc)
                tool_res = {"error": f"Error executing {tc.name}: {exc}"}
                summary = f"Execution error in {tc.name}: {exc}"

            if isinstance(tool_res, dict) and "error" in tool_res and err_msg is None:
                err_msg = str(tool_res["error"])

            latency_ms = int((time.perf_counter() - start_t) * 1000)
            steps.append(
                AgentStep(
                    tool=tc.name,
                    args=tc.arguments,
                    result_summary=summary,
                    latency_ms=latency_ms,
                    error=err_msg,
                )
            )
            step_count += 1

            # Feed tool output back into messages
            messages.append(
                Message(
                    role="tool",
                    content=json.dumps(tool_res),
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                )
            )

    # If the step cap was reached and no final turn was emitted
    if final_turn is None:
        messages.append(
            Message(
                role="user",
                content=(
                    f"Tool step limit reached ({MAX_TOOL_STEPS} steps). "
                    "Please provide your final answer now as structured JSON with "
                    "{'message': str, 'cited_job_ids': list[int]}."
                ),
            )
        )
        final_turn = llm.chat_with_tools(
            messages=messages,
            tools=[],
            prompt_version=AGENT_PROMPT_VERSION,
        )

    reply = parse_agent_reply(final_turn.text)

    # Grounding check in code: cited_job_ids must be a subset of IDs returned by tools in THIS turn
    cited_set = set(reply.cited_job_ids)
    invalid_ids = cited_set - observed_job_ids

    if invalid_ids:
        # Retry ONCE with the error
        retry_prompt = (
            "Grounding error: The following cited job IDs were not found in tool results: "
            f"{sorted(invalid_ids)}. You must only cite job IDs that were returned by tools in "
            "this conversation turn. Please provide your corrected final response as JSON with "
            "{'message': str, 'cited_job_ids': list[int]}."
        )
        messages.append(
            Message(
                role="assistant",
                content=final_turn.text or json.dumps(reply.model_dump()),
            )
        )
        messages.append(Message(role="user", content=retry_prompt))

        retry_turn = llm.chat_with_tools(
            messages=messages,
            tools=[],
            prompt_version=AGENT_PROMPT_VERSION,
        )
        reply = parse_agent_reply(retry_turn.text)

        # Check again after retry
        still_invalid = set(reply.cited_job_ids) - observed_job_ids
        if still_invalid:
            logger.warning(
                "grounding_violation",
                session_id=str(session.id),
                invalid_ids=sorted(still_invalid),
            )
            # Strip unknown IDs
            reply.cited_job_ids = [jid for jid in reply.cited_job_ids if jid in observed_job_ids]

    # Persist chat_messages including tool_calls (args and result summaries only)
    user_db_msg = ChatMessage(
        session_id=session.id,
        role=ChatMessageRole.user,
        content=message,
        tool_calls=None,
    )
    db.add(user_db_msg)

    tool_calls_payload = (
        [
            {
                "tool": s.tool,
                "args": s.args,
                "result_summary": s.result_summary,
                "latency_ms": s.latency_ms,
                "error": s.error,
            }
            for s in steps
        ]
        if steps
        else None
    )

    asst_db_msg = ChatMessage(
        session_id=session.id,
        role=ChatMessageRole.assistant,
        content=reply.message,
        tool_calls=tool_calls_payload,
    )
    db.add(asst_db_msg)
    db.commit()

    return reply, steps
