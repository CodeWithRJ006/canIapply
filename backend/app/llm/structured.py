import datetime
import hashlib
import json
import time
from typing import Any, TypeVar

import structlog
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.llm.types import LLMOutputError
from app.models import LLMCache

logger = structlog.get_logger()
T = TypeVar("T", bound=BaseModel)


def compute_cache_key(
    provider: str,
    model: str,
    prompt_version: str,
    system: str | None,
    prompt: str,
    schema_json: str,
) -> str:
    payload = f"{provider}|{model}|{prompt_version}|{system or ''}|{prompt}|{schema_json}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def execute_structured_call(
    call_provider_fn: Any,
    prompt: str,
    schema: type[T],
    *,
    provider: str,
    model: str,
    prompt_version: str,
    system: str | None = None,
    cache: bool = True,
    db: Session | None = None,
) -> T:
    """Executes structured completion with:

    - Rule 2: LLM cache read/write (unless cache=False)
    - Rule 2: validate -> on failure retry ONCE with error appended -> else LLMOutputError
    - Logging: provider, model, prompt_version, cache_hit, latency_ms, tokens (NEVER prompt)
    """
    schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
    cache_key = compute_cache_key(
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        system=system,
        prompt=prompt,
        schema_json=schema_json,
    )

    own_db = False
    if db is None and cache:
        try:
            db = SessionLocal()
            own_db = True
        except Exception:
            db = None

    try:
        # Check cache if allowed
        if cache and db is not None:
            try:
                cached_row = db.get(LLMCache, cache_key)
                if cached_row is not None:
                    logger.info(
                        "llm_call",
                        provider=provider,
                        model=model,
                        prompt_version=prompt_version,
                        cache_hit=True,
                        latency_ms=0,
                        input_tokens=0,
                        output_tokens=0,
                    )
                    try:
                        return schema.model_validate(cached_row.response)
                    except ValidationError:
                        pass  # If cached response failed validation for some reason, re-run
            except Exception:
                pass

        # Execute call
        start_time = time.perf_counter()
        raw_result, usage = call_provider_fn(prompt, schema, system=system)
        latency_ms = int((time.perf_counter() - start_time) * 1000)

        # Validate
        validated_obj: T | None = None
        try:
            if isinstance(raw_result, schema):
                validated_obj = raw_result
            elif isinstance(raw_result, dict):
                validated_obj = schema.model_validate(raw_result)
            elif isinstance(raw_result, str):
                parsed = json.loads(raw_result)
                validated_obj = schema.model_validate(parsed)
            else:
                raise ValueError(f"Unexpected raw result type: {type(raw_result)}")
        except Exception as first_err:
            # On failure retry ONCE with validation error appended
            logger.warning(
                "llm_structured_validation_failed_retrying",
                provider=provider,
                model=model,
                prompt_version=prompt_version,
                error=str(first_err),
            )
            err_msg = str(first_err)
            retry_prompt = (
                f"{prompt}\n\nValidation error: {err_msg}\n"
                "Please correct the output to match the required schema."
            )
            start_retry = time.perf_counter()
            try:
                raw_retry, usage_retry = call_provider_fn(retry_prompt, schema, system=system)
                latency_ms += int((time.perf_counter() - start_retry) * 1000)
                usage.input_tokens += usage_retry.input_tokens
                usage.output_tokens += usage_retry.output_tokens

                if isinstance(raw_retry, schema):
                    validated_obj = raw_retry
                elif isinstance(raw_retry, dict):
                    validated_obj = schema.model_validate(raw_retry)
                elif isinstance(raw_retry, str):
                    parsed = json.loads(raw_retry)
                    validated_obj = schema.model_validate(parsed)
                else:
                    raise ValueError(f"Unexpected retry raw result type: {type(raw_retry)}")
            except Exception as second_err:
                logger.error(
                    "llm_structured_retry_failed",
                    provider=provider,
                    model=model,
                    prompt_version=prompt_version,
                    error=str(second_err),
                )
                raise LLMOutputError(
                    f"Structured output failed twice: {second_err}"
                ) from second_err

        logger.info(
            "llm_call",
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            cache_hit=False,
            latency_ms=latency_ms,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )

        # Write to llm_cache if cache=True
        if cache and db is not None:
            try:
                response_dict = validated_obj.model_dump()
                cache_entry = LLMCache(
                    key=cache_key,
                    provider=provider,
                    model=model,
                    prompt_version=prompt_version,
                    response=response_dict,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    latency_ms=latency_ms,
                    created_at=datetime.datetime.now(datetime.UTC),
                )
                db.merge(cache_entry)
                db.commit()
            except Exception as cache_err:
                logger.warning("llm_cache_write_failed", error=str(cache_err))
                db.rollback()

        return validated_obj
    finally:
        if own_db and db is not None:
            db.close()
