from pydantic import BaseModel, Field

FLIP_PROMPT_VERSION = "flip.v1"
JUDGE_PROMPT_VERSION = "judge.v1"


class RoleQueryOut(BaseModel):
    role_query: str = Field(
        ...,
        description=(
            "A short natural search query for the job role without any location "
            "(e.g. 'Backend Engineer' or 'Machine Learning Specialist')."
        ),
    )


class JudgeJobItem(BaseModel):
    job_id: int
    grade: int = Field(
        ...,
        ge=0,
        le=2,
        description="Relevance grade: 0 (not relevant), 1 (partially), 2 (highly relevant)",
    )
    rationale: str = Field(..., description="One-line explanation for the grade")


class JudgeBatchOut(BaseModel):
    judgments: list[JudgeJobItem] = Field(default_factory=list)


class IntentQueriesOut(BaseModel):
    queries: list[str] = Field(..., description="List of user search queries")


def make_intent_queries_prompt(n: int = 15) -> str:
    return (
        f"Generate {n} diverse, realistic job search queries that job seekers would type into a "
        "job board search bar.\n"
        "Cover various domains (frontend, backend, data science, DevOps, product management), "
        "seniorities (intern, junior, senior, lead), and locations/skills.\n"
        f"Return exactly {n} short natural query strings.\n"
    )


def make_flip_role_prompt(title: str, description: str) -> str:
    return (
        "You are a search query specialist. Given this job title and description, "
        "write a short, natural search query that a candidate looking for this type of role "
        "would type.\n"
        "CRITICAL CONSTRAINT: Do NOT include ANY city, state, country, or location words "
        "(such as 'Bengaluru', 'Bangalore', 'Hyderabad', 'Pune', 'Remote', 'India', 'US', etc.).\n"
        "Output ONLY the role query.\n\n"
        f"Job Title: {title}\n"
        f"Description snippet: {description[:500]}\n"
    )


def make_judge_prompt(query: str, jobs: list[dict[str, str | int]]) -> str:
    jobs_formatted: list[str] = []
    for j in jobs:
        snippet = str(j.get("snippet", ""))[:300]
        jobs_formatted.append(f"--- Job ID: {j['id']} ---\nTitle: {j['title']}\nSnippet: {snippet}")
    jobs_text = "\n\n".join(jobs_formatted)

    return (
        "You are an expert search quality evaluator judging the relevance of job postings to "
        "a user's search query.\n\n"
        f'User Query: "{query}"\n\n'
        "Candidate Jobs to Grade:\n"
        f"{jobs_text}\n\n"
        "Instructions:\n"
        "Grade EVERY job above on a 3-point scale:\n"
        "- 2 (Highly relevant): Directly matches the core role, skills, and seniority requested.\n"
        "- 1 (Partially relevant): Tangentially related, adjacent role, or missing key aspects.\n"
        "- 0 (Not relevant): Off-topic, unrelated domain, or wrong role entirely.\n\n"
        "Provide exactly one judgment per Job ID with a concise one-line rationale.\n"
    )
