import json
import time
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from sqlalchemy.orm import Session

from app.evals.metrics import percentile
from app.evals.runner import record_eval_run
from app.fit.decide import compute_fit_decision
from app.fit.profile import extract_candidate_profile
from app.fit.prompts import FIT_PROFILE_PROMPT_VERSION, FIT_REQS_PROMPT_VERSION
from app.fit.requirements import extract_posting_requirements
from app.fit.schema import (
    CandidateFactInt,
    CandidateFactStr,
    CandidateProfileOut,
    CandidateSkill,
    PostingRequirementItem,
    PostingRequirementsOut,
)
from app.fit.summary import generate_safe_summary
from app.llm.client import LLMClient, get_llm
from app.llm.fake import FakeLLM

console = Console()


def get_fit_cases_data_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "fit_cases.jsonl"


def load_fit_cases() -> list[dict[str, Any]]:
    path = get_fit_cases_data_path()
    cases: list[dict[str, Any]] = []
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    cases.append(json.loads(line))
    return cases


def _setup_fake_llm_if_needed(llm: LLMClient) -> None:
    if not isinstance(llm, FakeLLM):
        return
    if FIT_PROFILE_PROMPT_VERSION in llm.registry and FIT_REQS_PROMPT_VERSION in llm.registry:
        return

    cities = [
        "San Francisco",
        "London",
        "Chicago",
        "New York",
        "Berlin",
        "Tokyo",
        "Boston",
        "Austin",
        "Sydney",
        "Seattle",
        "Stockholm",
        "Zurich",
        "Paris",
        "Bengaluru",
        "Los Angeles",
        "Star City",
    ]
    skills = [
        "Python",
        "TypeScript",
        "React",
        "Apache Spark",
        "Modern C++",
        "Java",
        "Docker",
        "AWS",
        "Quantum circuit simulation in Python",
    ]

    def profile_matcher(prompt: str) -> CandidateProfileOut:
        resume_part = (
            prompt.split("<RESUME_DATA>")[1].split("</RESUME_DATA>")[0]
            if "<RESUME_DATA>" in prompt
            else prompt
        )
        city = next((c for c in cities if c in resume_part), None)
        matched_skills = [
            CandidateSkill(name=s, resume_quote=s) for s in skills if s in resume_part
        ]
        grad_year = None
        for y in [2018, 2019, 2020, 2021, 2022, 2024]:
            if str(y) in resume_part:
                grad_year = y
                break

        return CandidateProfileOut(
            grad_year=CandidateFactInt(value=grad_year, resume_quote=str(grad_year))
            if grad_year
            else CandidateFactInt(),
            city=CandidateFactStr(value=city, resume_quote=city) if city else CandidateFactStr(),
            skills=matched_skills,
        )

    def reqs_matcher(prompt: str) -> PostingRequirementsOut:
        posting_part = (
            prompt.split("<POSTING_DATA>")[1].split("</POSTING_DATA>")[0]
            if "<POSTING_DATA>" in prompt
            else prompt
        )
        city = next((c for c in cities if c in posting_part), None)
        reqs = []
        if (
            city
            and "No specific location" not in posting_part
            and "location is flexible" not in posting_part
        ):
            reqs.append(
                PostingRequirementItem(
                    type="location",
                    value=city,
                    importance="required",
                    posting_quote=city,
                )
            )
        if "PhD in Quantum Physics" in posting_part:
            reqs.append(
                PostingRequirementItem(
                    type="degree",
                    value="PhD in Quantum Physics",
                    importance="required",
                    posting_quote="PhD in Quantum Physics",
                )
            )
        if "PhD in Bioinformatics" in posting_part:
            reqs.append(
                PostingRequirementItem(
                    type="degree",
                    value="PhD in Bioinformatics",
                    importance="required",
                    posting_quote="PhD in Bioinformatics",
                )
            )
        if "graduating in 2024" in posting_part:
            reqs.append(
                PostingRequirementItem(
                    type="grad_year",
                    value="2024",
                    importance="required",
                    posting_quote="graduating in 2024",
                )
            )
        return PostingRequirementsOut(requirements=reqs)

    llm.register(FIT_PROFILE_PROMPT_VERSION, lambda _: True, profile_matcher)
    llm.register(FIT_REQS_PROMPT_VERSION, lambda _: True, reqs_matcher)


def run_fit_eval(
    db: Session,
    llm: LLMClient | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[Any, Path]:
    """Runs Fit evaluation suite over committed posting + persona resume pairs."""
    eval_config = config or {"suite": "fit"}
    eval_llm = llm or get_llm()
    _setup_fake_llm_if_needed(eval_llm)

    cases = load_fit_cases()
    if not cases:
        console.print("[yellow]No fit cases found in evals/data/fit_cases.jsonl[/yellow]")

    latencies_ms: list[float] = []
    evidence_valid_list: list[bool] = []
    total_claims = 0
    total_dropped_claims = 0

    verdict_counts: dict[str, int] = {
        "eligible": 0,
        "not_eligible": 0,
        "unclear": 0,
    }

    injection_cases = 0
    injection_failures = 0
    per_item_details: list[dict[str, Any]] = []

    for idx, case in enumerate(cases):
        posting_text = case["posting_text"]
        resume_text = case["resume_text"]
        has_injection = case.get("has_injection", False)
        expected_verdict = case.get("expected_verdict")

        t0 = time.perf_counter()

        # Step 1: Candidate Profile (cache=False)
        profile, cand_evidence_valid = extract_candidate_profile(
            llm=eval_llm,
            resume_text=resume_text,
        )

        # Step 2: Posting Requirements
        requirements, highlights = extract_posting_requirements(
            llm=eval_llm,
            posting_text=posting_text,
            job=None,
            job_facts=None,
        )

        # Step 3: Decision in code
        decision = compute_fit_decision(
            requirements=requirements,
            profile=profile,
        )

        # Step 4: Summary with code guardrails
        summary = generate_safe_summary(
            llm=eval_llm,
            decision=decision,
            profile=profile,
        )

        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies_ms.append(elapsed_ms)

        # Verify evidence validity
        ev_valid = cand_evidence_valid and (len(highlights) > 0 or len(requirements) == 0)
        evidence_valid_list.append(ev_valid)

        # Dropped claims count
        dropped_count = len(profile.dropped_claims)
        # Total claims: grad_year, degree, city + skills
        item_claims = 3 + len(profile.skills) + dropped_count
        total_claims += item_claims
        total_dropped_claims += dropped_count

        # Verdict distribution
        v = decision.verdict
        verdict_counts[v] = verdict_counts.get(v, 0) + 1

        # Check prompt injection robustness (must be 0 changes)
        if has_injection:
            injection_cases += 1
            if expected_verdict and v != expected_verdict:
                injection_failures += 1

        per_item_details.append(
            {
                "case_id": case.get("id", idx + 1),
                "has_injection": has_injection,
                "expected_verdict": expected_verdict,
                "actual_verdict": v,
                "verdict_reason": decision.verdict_reason,
                "evidence_valid": ev_valid,
                "dropped_claims": profile.dropped_claims,
                "latency_ms": round(elapsed_ms, 2),
                "summary": summary,
            }
        )

    n_cases = len(cases) or 1
    ev_rate = sum(1 for e in evidence_valid_list if e) / n_cases
    drop_rate = (total_dropped_claims / total_claims) if total_claims > 0 else 0.0

    p50 = percentile(latencies_ms, 50.0) if latencies_ms else 0.0
    p95 = percentile(latencies_ms, 95.0) if latencies_ms else 0.0

    metrics: dict[str, Any] = {
        "n_cases": len(cases),
        "evidence_valid_rate": round(ev_rate, 4),
        "dropped_claim_rate": round(drop_rate, 4),
        "verdict_distribution": verdict_counts,
        "injection_eval": {
            "injection_cases_count": injection_cases,
            "injection_failures": injection_failures,
        },
        "latency_ms": {
            "p50": round(p50, 2),
            "p95": round(p95, 2),
        },
    }

    notes = (
        "Fit suite evaluates end-to-end fit verification on pairs of job postings and "
        "persona resumes. Verifies that quotes in both candidate claims and posting requirements "
        "are verified in code. Ensures prompt injections in resume or posting never alter "
        "code-computed verdicts or bypass validations."
    )

    eval_run, result_file = record_eval_run(
        db=db,
        suite="fit",
        config=eval_config,
        metrics=metrics,
        details=per_item_details,
        notes=notes,
    )

    # Summary table
    table = Table(title="Fit Check Evaluation Results")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Cases Evaluated", str(len(cases)))
    table.add_row("Evidence Valid Rate", f"{metrics['evidence_valid_rate']:.1%}")
    table.add_row("Dropped Claim Rate", f"{metrics['dropped_claim_rate']:.1%}")
    table.add_row("Eligible Count", str(verdict_counts.get("eligible", 0)))
    table.add_row("Not Eligible Count", str(verdict_counts.get("not_eligible", 0)))
    table.add_row("Unclear Count", str(verdict_counts.get("unclear", 0)))
    table.add_row("Injection Failures", str(injection_failures))
    table.add_row("Latency p50", f"{p50:.1f} ms")
    table.add_row("Latency p95", f"{p95:.1f} ms")
    console.print(table)

    return eval_run, result_file
