import re
from typing import Literal

from app.extract.pipeline import CITY_ALIAS_MAP
from app.fit.schema import (
    DecisionResult,
    PostingRequirementItem,
    RequirementRow,
    RequirementStatus,
    SkillEvidenceCounts,
    SkillEvidenceItem,
    VerifiedCandidateProfile,
)

SKILL_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "golang": "go",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "k8s": "kubernetes",
    "py": "python",
    "ml": "machine learning",
    "gcp": "google cloud",
}


def canonical_skill(name: str) -> str:
    norm = re.sub(r"[^\w\s\+\#]", " ", name).lower().strip()
    norm = re.sub(r"\s+", " ", norm)
    return SKILL_ALIASES.get(norm, norm)


def is_skill_evidenced(req_name: str, cand_skills: set[str]) -> bool:
    target = canonical_skill(req_name)
    if not target:
        return False
    canon_cands = {canonical_skill(c) for c in cand_skills}
    if target in canon_cands:
        return True
    pattern = re.compile(rf"(?<![\w\+\#]){re.escape(target)}(?![\w\+\#])")
    for c in canon_cands:
        if pattern.search(c):
            return True
    return False


def normalize_city_name(city: str | None) -> str | None:
    if not city:
        return None
    c = city.strip().lower()
    return CITY_ALIAS_MAP.get(c, city.strip())


def parse_grad_years(val_str: str) -> tuple[int | None, int | None]:
    """Extracts min and max grad year from requirement value string."""
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", val_str)]
    if not years:
        return None, None
    if len(years) == 1:
        y = years[0]
        lower = val_str.lower()
        if any(w in lower for w in ("+", "or later", "after", "min", "from")):
            return y, None
        if any(w in lower for w in ("or earlier", "before", "max", "upto", "up to", "<=")):
            return None, y
        return y, y
    return min(years), max(years)


def check_hard_requirement(
    req: PostingRequirementItem,
    profile: VerifiedCandidateProfile,
) -> tuple[RequirementStatus, str | None]:
    """Checks a single hard requirement against candidate facts.

    Returns (status, your_value_display).
    """
    req_type = req.type

    if req_type == "location":
        your_val = profile.city
        if your_val is None:
            return "unknown", "Unknown"

        cand_norm = normalize_city_name(your_val)
        posting_norm = normalize_city_name(req.value)

        if cand_norm and posting_norm:
            if (
                cand_norm.lower() == posting_norm.lower()
                or posting_norm.lower() in cand_norm.lower()
            ):
                return "met", your_val
            else:
                return "not_met", your_val
        return "unknown", your_val

    elif req_type == "remote":
        val_lower = req.value.strip().lower()
        if val_lower in ("not_stated", "not stated", "unknown", ""):
            return "unknown", profile.city or "Unknown"
        posting_remote = "true" in val_lower or "remote" in val_lower
        if posting_remote:
            return "met", "Remote / Any"
        # In-office required
        if profile.city is None:
            return "unknown", "Unknown"
        cand_norm = normalize_city_name(profile.city)
        quote_lower = req.posting_quote.lower()
        if cand_norm and cand_norm.lower() in quote_lower:
            return "met", profile.city
        # Check if quote names a different city
        for alias, canonical in CITY_ALIAS_MAP.items():
            if alias in quote_lower or canonical.lower() in quote_lower:
                return "not_met", profile.city
        return "not_met", profile.city

    elif req_type == "grad_year":
        your_year = profile.grad_year
        if your_year is None:
            return "unknown", "Unknown"

        min_y, max_y = parse_grad_years(req.value)
        if min_y is None and max_y is None:
            min_y, max_y = parse_grad_years(req.posting_quote)

        if min_y is None and max_y is None:
            return "unknown", str(your_year)

        if min_y is not None and your_year < min_y:
            return "not_met", str(your_year)
        if max_y is not None and your_year > max_y:
            return "not_met", str(your_year)
        return "met", str(your_year)

    elif req_type == "degree":
        your_degree = profile.degree
        if your_degree is None:
            return "unknown", "Unknown"

        d_cand = your_degree.lower()
        d_req = req.value.lower()

        # Check if CS/Tech is required
        cs_terms = {
            "computer science",
            "cs",
            "software engineering",
            "computer engineering",
            "information technology",
        }
        req_is_cs = any(re.search(rf"\b{re.escape(t)}\b", d_req) for t in cs_terms)
        cand_is_cs = any(re.search(rf"\b{re.escape(t)}\b", d_cand) for t in cs_terms)

        if req_is_cs:
            if cand_is_cs:
                return "met", your_degree
            else:
                return "not_met", your_degree

        # General degree word match (words >= 3 chars, excluding common stop words)
        stop_words = {"degree", "required", "field", "related", "equivalent", "plus", "and", "the"}
        req_words = {w for w in re.findall(r"\b\w{3,}\b", d_req) if w not in stop_words}
        cand_words = set(re.findall(r"\b\w{3,}\b", d_cand))

        if req_words and (req_words & cand_words):
            return "met", your_degree
        return "not_met", your_degree

    elif req_type == "employment_type":
        # Unless candidate explicitly restricted, treat as met if applying
        return "met", req.value

    return "unknown", "Unknown"


def compute_fit_decision(
    requirements: list[PostingRequirementItem],
    profile: VerifiedCandidateProfile,
) -> DecisionResult:
    """Computes:

    1. Eligibility verdict (strictly from stated hard requirements)
    2. Skill evidence counts (case-insensitive, canonical alias map)
    3. Output tables and counts. NO percentage score anywhere.
    """
    hard_types = {"location", "remote", "grad_year", "degree", "employment_type"}
    stated_hard_reqs = [r for r in requirements if r.type in hard_types]

    requirements_table: list[RequirementRow] = []
    hard_statuses: list[RequirementStatus] = []

    for req in stated_hard_reqs:
        status, your_val = check_hard_requirement(req, profile)
        hard_statuses.append(status)
        requirements_table.append(
            RequirementRow(
                requirement=f"{req.type.replace('_', ' ').capitalize()}: {req.value}",
                type=req.type,
                importance=req.importance,
                your_value=your_val,
                status=status,
                posting_quote=req.posting_quote,
            )
        )

    # Verdict computation
    verdict: Literal["eligible", "not_eligible", "unclear"]
    verdict_reason: str | None = None

    if not stated_hard_reqs:
        verdict = "unclear"
        verdict_reason = "posting states no mandatory conditions"
    elif any(s == "not_met" for s in hard_statuses):
        verdict = "not_eligible"
    elif all(s == "met" for s in hard_statuses):
        verdict = "eligible"
    else:
        verdict = "unclear"

    # Skill Evidence computation
    cand_canonical_skills = {canonical_skill(s) for s in profile.skills}

    skill_reqs = [r for r in requirements if r.type == "skill"]
    skills_evidence: list[SkillEvidenceItem] = []

    required_evidenced = 0
    required_total = 0
    preferred_evidenced = 0
    preferred_total = 0

    for req in skill_reqs:
        is_ev = is_skill_evidenced(req.value, cand_canonical_skills)
        skills_evidence.append(
            SkillEvidenceItem(
                name=req.value,
                importance=req.importance,
                evidenced=is_ev,
                posting_quote=req.posting_quote,
            )
        )
        if req.importance == "required":
            required_total += 1
            if is_ev:
                required_evidenced += 1
        else:
            preferred_total += 1
            if is_ev:
                preferred_evidenced += 1

    counts = SkillEvidenceCounts(
        required_evidenced=required_evidenced,
        required_total=required_total,
        preferred_evidenced=preferred_evidenced,
        preferred_total=preferred_total,
    )

    return DecisionResult(
        verdict=verdict,
        verdict_reason=verdict_reason,
        requirements_table=requirements_table,
        skills=skills_evidence,
        skill_counts=counts,
    )
