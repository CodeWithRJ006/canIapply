import re
from typing import Any

import structlog
from pydantic import ValidationError

from app.evidence import verify_quote_against_sources
from app.extract.prompts import EXTRACT_SYSTEM_PROMPT, PROMPT_VERSION, build_extract_prompt
from app.extract.schema import JobFactsOut
from app.llm.client import LLMClient

logger = structlog.get_logger()

# City alias map: old/alternate names -> canonical names
CITY_ALIAS_MAP: dict[str, str] = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "madras": "Chennai",
    "chennai": "Chennai",
    "calcutta": "Kolkata",
    "kolkata": "Kolkata",
    "new delhi": "Delhi",
    "delhi": "Delhi",
}


def parse_location_raw(location_raw: str | None) -> dict[str, Any]:
    """Deterministic helper to extract {city, is_remote} from raw location string.

    - Uses the same alias map and remote detection.
    - Returns None when ambiguous (e.g. multiple distinct cities).
    - NEVER calls the LLM (used by evals as independent ground truth).
    """
    if not location_raw or not location_raw.strip():
        return {"city": None, "is_remote": None}

    raw_lower = location_raw.lower()

    # Remote detection
    is_remote: bool | None = None
    if "remote" in raw_lower or "anywhere" in raw_lower or "work from home" in raw_lower:
        is_remote = True

    # Detect cities in the string
    found_cities: set[str] = set()
    for alias, canonical in CITY_ALIAS_MAP.items():
        # Match as word boundary
        pattern = rf"\b{re.escape(alias)}\b"
        if re.search(pattern, raw_lower):
            found_cities.add(canonical)

    # Common global cities
    common_cities = [
        "London",
        "Dublin",
        "Singapore",
        "New York",
        "San Francisco",
        "Chicago",
        "Seattle",
        "Austin",
        "Boston",
        "Toronto",
        "Vancouver",
        "Tokyo",
        "Stockholm",
        "Berlin",
        "Amsterdam",
        "Paris",
        "Sydney",
    ]
    for city in common_cities:
        pattern = rf"\b{re.escape(city.lower())}\b"
        if re.search(pattern, raw_lower):
            found_cities.add(city)

    found_city: str | None = None
    if len(found_cities) == 1:
        found_city = next(iter(found_cities))
    elif len(found_cities) > 1:
        # Ambiguous multiple cities -> return None
        found_city = None

    return {"city": found_city, "is_remote": is_remote}


def canonicalize_city(city: str | None) -> str | None:
    if not city or not city.strip():
        return None
    cleaned = city.strip()
    return CITY_ALIAS_MAP.get(cleaned.lower(), cleaned)


def post_process_extracted_facts(
    raw_facts: JobFactsOut,
    title: str,
    location_raw: str,
    description_text: str,
) -> tuple[JobFactsOut, dict[str, str]]:
    """Applies post-processing rules to extracted facts:

    1. City alias map canonicalization
    2. Remote rule override: if location_raw clearly states remote, is_remote=True wins over LLM
    3. Verifies quotes against description and location_raw.
       Any field whose quote fails verification is set to null (or empty/unknown),
       confidence set to 0.0, and recorded in evidence_failures.
    """
    evidence_failures: dict[str, str] = {}
    sources = [description_text, location_raw, title]

    # Verify quotes for all fields
    fields_to_check = [
        "city",
        "country",
        "is_remote",
        "employment_type",
        "grad_year_min",
        "grad_year_max",
        "degree_requirements",
        "stipend_text",
    ]

    facts_dict = raw_facts.model_dump()
    evidence_dict = dict(raw_facts.evidence)
    confidence_dict = dict(raw_facts.confidence)

    for field in fields_to_check:
        val = facts_dict.get(field)
        # Skip checking if field is null or default unknown/empty
        if val is None or val == "unknown" or val == []:
            continue

        quote = evidence_dict.get(field)
        if not quote:
            # Non-null field without quote -> fail verification
            evidence_failures[field] = "Missing quote"
            _nullify_field(facts_dict, confidence_dict, field)
            continue

        ok, _, _, _ = verify_quote_against_sources(quote, sources)
        if not ok:
            # Quote failed verification
            evidence_failures[field] = f"Quote not found in source text: {quote[:80]}"
            _nullify_field(facts_dict, confidence_dict, field)

    # Canonicalize city
    if facts_dict["city"]:
        facts_dict["city"] = canonicalize_city(facts_dict["city"])

    # Remote rule override from location_raw
    loc_parse = parse_location_raw(location_raw)
    if loc_parse["is_remote"] is True:
        if facts_dict["is_remote"] is not True:
            logger.info(
                "remote_rule_override",
                location_raw=location_raw,
                llm_val=facts_dict["is_remote"],
            )
            facts_dict["is_remote"] = True
            confidence_dict["is_remote"] = 1.0

    facts_dict["evidence"] = evidence_dict
    facts_dict["confidence"] = confidence_dict

    try:
        final_facts = JobFactsOut.model_validate(facts_dict)
    except ValidationError:
        final_facts = raw_facts

    return final_facts, evidence_failures


def _nullify_field(
    facts_dict: dict[str, Any], confidence_dict: dict[str, float], field: str
) -> None:
    if field == "employment_type":
        facts_dict[field] = "unknown"
    elif field == "degree_requirements":
        facts_dict[field] = []
    else:
        facts_dict[field] = None
    confidence_dict[field] = 0.0


def extract_job_facts(
    llm: LLMClient,
    title: str,
    location_raw: str,
    description_text: str,
) -> tuple[JobFactsOut, dict[str, str]]:
    prompt = build_extract_prompt(
        title=title,
        location_raw=location_raw,
        description_text=description_text,
    )
    raw_facts = llm.complete_structured(
        prompt=prompt,
        schema=JobFactsOut,
        prompt_version=PROMPT_VERSION,
        system=EXTRACT_SYSTEM_PROMPT,
        cache=True,
    )
    return post_process_extracted_facts(
        raw_facts=raw_facts,
        title=title,
        location_raw=location_raw,
        description_text=description_text,
    )
