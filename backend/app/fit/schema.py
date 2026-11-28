from typing import Any, Literal

from pydantic import BaseModel, Field


# Candidate facts
class CandidateFactInt(BaseModel):
    value: int | None = None
    resume_quote: str | None = None


class CandidateFactStr(BaseModel):
    value: str | None = None
    resume_quote: str | None = None


class CandidateSkill(BaseModel):
    name: str
    resume_quote: str


class CandidateProfileOut(BaseModel):
    grad_year: CandidateFactInt = Field(default_factory=CandidateFactInt)
    degree: CandidateFactStr = Field(default_factory=CandidateFactStr)
    city: CandidateFactStr = Field(default_factory=CandidateFactStr)
    skills: list[CandidateSkill] = Field(default_factory=list)


class VerifiedCandidateProfile(BaseModel):
    grad_year: int | None = None
    degree: str | None = None
    city: str | None = None
    skills: list[str] = Field(default_factory=list)
    dropped_claims: list[str] = Field(default_factory=list)


# Posting requirements
RequirementType = Literal[
    "location", "remote", "grad_year", "degree", "employment_type", "skill", "experience"
]
ImportanceType = Literal["required", "preferred"]
RequirementStatus = Literal["met", "not_met", "unknown"]


class PostingRequirementItem(BaseModel):
    type: RequirementType
    value: str
    importance: ImportanceType
    posting_quote: str


class PostingRequirementsOut(BaseModel):
    requirements: list[PostingRequirementItem] = Field(default_factory=list)


# Decision models
class RequirementRow(BaseModel):
    requirement: str
    type: RequirementType
    importance: ImportanceType
    your_value: str | None
    status: RequirementStatus
    posting_quote: str


class SkillEvidenceItem(BaseModel):
    name: str
    importance: ImportanceType
    evidenced: bool
    posting_quote: str


class SkillEvidenceCounts(BaseModel):
    required_evidenced: int
    required_total: int
    preferred_evidenced: int
    preferred_total: int


class DecisionResult(BaseModel):
    verdict: Literal["eligible", "not_eligible", "unclear"]
    verdict_reason: str | None = None
    requirements_table: list[RequirementRow]
    skills: list[SkillEvidenceItem]
    skill_counts: SkillEvidenceCounts


class HighlightItem(BaseModel):
    start: int
    end: int
    quote: str
    type: str


class FitCheckResponse(BaseModel):
    id: str
    verdict: Literal["eligible", "not_eligible", "unclear"]
    requirements_table: list[RequirementRow]
    skill_evidence: dict[str, Any]
    highlights: list[HighlightItem]
    dropped_claims: list[str]
    evidence_valid: bool
    summary: str
    latency_ms: int
    similar: list[dict[str, Any]]
