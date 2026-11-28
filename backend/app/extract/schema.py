from typing import Literal

from pydantic import BaseModel, Field


class JobFactsOut(BaseModel):
    city: str | None = None
    country: str | None = None
    is_remote: bool | None = None
    employment_type: Literal["internship", "full_time", "contract", "unknown"] = "unknown"
    grad_year_min: int | None = None
    grad_year_max: int | None = None
    degree_requirements: list[str] = Field(default_factory=list)
    stipend_text: str | None = None
    evidence: dict[str, str] = Field(default_factory=dict)
    confidence: dict[str, float] = Field(default_factory=dict)
