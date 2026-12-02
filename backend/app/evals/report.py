"""Generate evals/RESULTS.md from the latest real evaluation JSON files in evals/results/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def get_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent


def load_latest_results(results_dir: Path) -> dict[str, dict[str, Any]]:
    """Loads the latest JSON file per suite from results_dir (excluding fixtures/)."""
    latest: dict[str, tuple[str, dict[str, Any]]] = {}
    for path in sorted(results_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        suite = data.get("suite") or data.get("config", {}).get("suite")
        if not suite:
            continue
        ts = str(data.get("timestamp") or path.stem)
        if suite not in latest or ts > latest[suite][0]:
            latest[suite] = (ts, data)
    return {k: v[1] for k, v in latest.items()}


def format_pct_ci(rate: float | None, ci: list[float] | None, n: int | None) -> str:
    if rate is None:
        return "—"
    pct = f"{rate * 100:.1f}%"
    if ci and len(ci) == 2:
        pct += f" (95% CI: {ci[0] * 100:.1f}%–{ci[1] * 100:.1f}%)"
    if n is not None:
        pct += f", n={n}"
    return pct


def render_results_markdown(results: dict[str, dict[str, Any]]) -> str:
    lines: list[str] = [
        "# CanIApply Evaluation Results",
        "",
        "_Generated automatically by `make eval-report` from `evals/results/*.json`. "
        "Never hand-edit._",
        "",
    ]

    if "constraint_flip" in results:
        cf = results["constraint_flip"]
        m = cf.get("metrics", {})
        snap = cf.get("dataset_snapshot", {})
        prov = m.get("ground_truth_provenance", {})
        lines.extend(
            [
                "## 1. Constraint Flip Suite",
                f"- **Run timestamp**: `{cf.get('timestamp', 'unknown')}` | "
                f"**Git SHA**: `{cf.get('git_sha', 'unknown')}`",
                f"- **Corpus snapshot**: `{snap.get('open_jobs', 0)}` open jobs, "
                f"SHA-256 `{snap.get('sha256', '')}`",
                f"- **Evaluated jobs**: `n = {m.get('n_evaluated_jobs', 0)}` | "
                f"**Verified hits**: `{prov.get('n_verified', 0)}`",
                "",
                "| Mode | Violation@10 (Flip) | Violation@10 (Match) | Source Recall@10 (Match) |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        modes = m.get("modes", {})
        for mode_name in ("keyword", "vector", "hybrid", "hybrid_filtered"):
            if mode_name not in modes:
                continue
            md = modes[mode_name]
            v_flip = format_pct_ci(
                md.get("violation_at_10_flip"),
                md.get("violation_at_10_flip_ci"),
                md.get("n_flip_verified"),
            )
            v_match = format_pct_ci(
                md.get("violation_at_10_match"),
                md.get("violation_at_10_match_ci"),
                md.get("n_match_verified"),
            )
            rec = format_pct_ci(
                md.get("source_job_in_top10_match_rate"),
                md.get("source_job_in_top10_match_rate_ci"),
                md.get("n_queries"),
            )
            lines.append(f"| `{mode_name}` | {v_flip} | {v_match} | {rec} |")
        lines.append("")

    if "extraction" in results:
        ex = results["extraction"]
        m = ex.get("metrics", {})
        lines.extend(
            [
                "## 2. Extraction Suite",
                f"- **Run timestamp**: `{ex.get('timestamp', 'unknown')}` | "
                f"**Git SHA**: `{ex.get('git_sha', 'unknown')}`",
                f"- **Labeled jobs**: `n = {m.get('n_labeled', 0)}` | "
                f"**City accuracy**: `{m.get('accuracy_city', 0) * 100:.1f}%`",
                "",
            ]
        )

    if "relevance" in results:
        rel = results["relevance"]
        m = rel.get("metrics", {})
        kappa = m.get("judge_agreement", {}).get("cohen_kappa")
        lines.extend(
            [
                "## 3. Relevance Suite",
                f"- **Run timestamp**: `{rel.get('timestamp', 'unknown')}` | "
                f"**Git SHA**: `{rel.get('git_sha', 'unknown')}`",
                f"- **Queries**: `n = {m.get('n_queries', 0)}` | "
                f"**Judge-Human Cohen's kappa**: `{kappa}`",
                "",
            ]
        )

    if "fit" in results:
        ft = results["fit"]
        m = ft.get("metrics", {})
        lines.extend(
            [
                "## 4. Fit Evidence Suite",
                f"- **Run timestamp**: `{ft.get('timestamp', 'unknown')}` | "
                f"**Git SHA**: `{ft.get('git_sha', 'unknown')}`",
                f"- **Cases**: `n = {m.get('n_cases', 0)}` | "
                f"**Evidence valid rate**: `{m.get('evidence_valid_rate', 0) * 100:.1f}%`",
                "",
            ]
        )

    return "\n".join(lines)


def main() -> None:
    root = get_repo_root()
    results_dir = root / "evals" / "results"
    out_path = root / "evals" / "RESULTS.md"
    results = load_latest_results(results_dir)
    out_path.write_text(render_results_markdown(results), encoding="utf-8")
    print(f"Wrote {out_path} from {len(results)} suites.")


if __name__ == "__main__":
    main()
