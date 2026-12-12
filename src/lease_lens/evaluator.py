"""Evaluation engine for benchmarking models on accuracy, latency, and cost."""

import json
import math
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field

from lease_lens.auditor import audit_lease
from lease_lens.extractor import extract_lease
from lease_lens.pdf_loader import load_pdf


class FieldScore(BaseModel):
    """Per-field comparison between ground truth and extracted value."""

    field_name: str
    expected: Any
    actual: Any
    matched: bool


class CaseEvalResult(BaseModel):
    """Evaluation outcome for one PDF evaluated by one model."""

    case_id: str
    file_name: str
    category: str
    provider: str
    model: str
    input_mode: str
    schema_valid: bool
    error: str | None = None
    field_accuracy_pct: float = Field(ge=0, le=100)
    field_scores: list[FieldScore] = Field(default_factory=list)
    flag_recall_pct: float = Field(ge=0, le=100)
    human_review_correct: bool
    citations_ok: bool
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    retries: int = Field(default=0, ge=0)


class ModelEvalSummary(BaseModel):
    """Aggregated benchmark metrics for one model across all golden cases."""

    provider: str
    model: str
    cases_run: int = Field(ge=0)
    schema_pass_rate_pct: float = Field(ge=0, le=100)
    avg_field_accuracy_pct: float = Field(ge=0, le=100)
    avg_flag_recall_pct: float = Field(ge=0, le=100)
    human_review_accuracy_pct: float = Field(ge=0, le=100)
    avg_latency_ms: int = Field(ge=0)
    p95_latency_ms: int = Field(ge=0)
    total_cost_usd: float = Field(ge=0)
    cost_per_1000_leases_usd: float = Field(ge=0)
    case_results: list[CaseEvalResult] = Field(default_factory=list)


def values_match(expected: Any, actual: Any) -> bool:
    """Compare expected vs extracted values with type-aware normalization."""
    if expected is None:
        return actual is None
    if actual is None:
        return False

    # Check bool before int/float because bool is a subclass of int in Python.
    if isinstance(expected, bool):
        return isinstance(actual, bool) and expected is actual

    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)) and not isinstance(actual, bool):
        return abs(float(expected) - float(actual)) <= 0.01

    if isinstance(actual, date):
        actual = actual.isoformat()
    if isinstance(expected, date):
        expected = expected.isoformat()

    norm_exp = " ".join(str(expected).strip().lower().split())
    norm_act = " ".join(str(actual).strip().lower().split())
    return norm_exp == norm_act


def load_golden_cases(path: str | Path) -> list[dict[str, Any]]:
    """Load golden ground-truth evaluation cases from JSON."""
    raw = Path(path).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in {path}")
    return data


def evaluate_case(
    case: dict[str, Any],
    repo_root: Path,
    provider: str,
    model: str | None = None,
) -> CaseEvalResult:
    """Run extraction + deterministic audit on one golden case and score it."""
    pdf_path = repo_root / case["pdf_path"]
    case_id = case["case_id"]
    category = case.get("category", "general")
    expected_fields: dict[str, Any] = case.get("expected_fields", {})
    expected_flags: list[str] = case.get("expected_required_flags", [])
    expected_review: bool = bool(case.get("expected_needs_human_review", False))
    min_citations: int = int(case.get("min_citations", 0))

    try:
        doc = load_pdf(pdf_path)
        result = extract_lease(pdf_path, provider=provider, model=model)
        audit = audit_lease(result.extraction, doc=doc)
    except Exception as exc:  # noqa: BLE001 - benchmark records failures instead of aborting
        return CaseEvalResult(
            case_id=case_id,
            file_name=pdf_path.name,
            category=category,
            provider=provider,
            model=model or "default",
            input_mode="error",
            schema_valid=False,
            error=f"{type(exc).__name__}: {exc}",
            field_accuracy_pct=0.0,
            field_scores=[],
            flag_recall_pct=0.0,
            human_review_correct=False,
            citations_ok=False,
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            retries=0,
        )

    ext = result.extraction
    scores: list[FieldScore] = []
    for field_name, exp_val in expected_fields.items():
        act_val = getattr(ext, field_name, None)
        scores.append(
            FieldScore(
                field_name=field_name,
                expected=exp_val,
                actual=act_val.isoformat() if isinstance(act_val, date) else act_val,
                matched=values_match(exp_val, act_val),
            )
        )

    matched_count = sum(1 for s in scores if s.matched)
    field_accuracy = round((matched_count / len(scores)) * 100, 1) if scores else 100.0

    actual_flag_codes = {flag.code for flag in audit.flags}
    if expected_flags:
        hit_flags = sum(1 for code in expected_flags if code in actual_flag_codes)
        flag_recall = round((hit_flags / len(expected_flags)) * 100, 1)
    else:
        has_high_fp = any(flag.severity == "high" for flag in audit.flags)
        flag_recall = 0.0 if has_high_fp else 100.0

    m = result.metrics
    return CaseEvalResult(
        case_id=case_id,
        file_name=pdf_path.name,
        category=category,
        provider=m.provider,
        model=m.model,
        input_mode=m.input_mode,
        schema_valid=True,
        field_accuracy_pct=field_accuracy,
        field_scores=scores,
        flag_recall_pct=flag_recall,
        human_review_correct=(audit.needs_human_review == expected_review),
        citations_ok=(len(ext.citations) >= min_citations),
        latency_ms=m.latency_ms,
        input_tokens=m.input_tokens,
        output_tokens=m.output_tokens,
        estimated_cost_usd=m.estimated_cost_usd,
        retries=m.retries,
    )


def evaluate_model(
    golden_cases: list[dict[str, Any]],
    repo_root: Path,
    provider: str,
    model: str | None = None,
    delay_seconds: float = 0.0,
    on_case_done: Callable[[int, int, CaseEvalResult], None] | None = None,
) -> ModelEvalSummary:
    """Evaluate one provider/model across all golden cases and aggregate metrics."""
    results: list[CaseEvalResult] = []
    total = len(golden_cases)

    for idx, case in enumerate(golden_cases, start=1):
        if idx > 1 and delay_seconds > 0 and provider != "mock":
            time.sleep(delay_seconds)
        res = evaluate_case(case, repo_root=repo_root, provider=provider, model=model)
        results.append(res)
        if on_case_done is not None:
            on_case_done(idx, total, res)

    n = len(results)
    if n == 0:
        raise ValueError("golden_cases must contain at least one case")

    latencies = sorted(r.latency_ms for r in results)
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    total_cost = round(sum(r.estimated_cost_usd for r in results), 6)
    resolved_model = results[0].model

    return ModelEvalSummary(
        provider=provider,
        model=resolved_model,
        cases_run=n,
        schema_pass_rate_pct=round(sum(1 for r in results if r.schema_valid) / n * 100, 1),
        avg_field_accuracy_pct=round(sum(r.field_accuracy_pct for r in results) / n, 1),
        avg_flag_recall_pct=round(sum(r.flag_recall_pct for r in results) / n, 1),
        human_review_accuracy_pct=round(sum(1 for r in results if r.human_review_correct) / n * 100, 1),
        avg_latency_ms=round(sum(latencies) / n),
        p95_latency_ms=latencies[p95_idx],
        total_cost_usd=total_cost,
        cost_per_1000_leases_usd=round((total_cost / n) * 1000, 4),
        case_results=results,
    )


def format_markdown_report(summaries: list[ModelEvalSummary]) -> str:
    """Render side-by-side comparison and per-case breakdown tables in Markdown."""
    lines: list[str] = [
        "## Model Benchmark Comparison",
        "",
        "| Model | Schema Pass | Field Accuracy | Flag Recall | Human Review Acc | Avg Latency | p95 Latency | Est. Cost / 1k Leases |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| `{s.provider}/{s.model}` | {s.schema_pass_rate_pct:.1f}% | "
            f"{s.avg_field_accuracy_pct:.1f}% | {s.avg_flag_recall_pct:.1f}% | "
            f"{s.human_review_accuracy_pct:.1f}% | {s.avg_latency_ms} ms | "
            f"{s.p95_latency_ms} ms | ${s.cost_per_1000_leases_usd:.4f} |"
        )

    lines.extend(["", "## Per-Case Breakdown", ""])
    lines.append("| Case ID | Model | Mode | Field Acc | Flag Recall | Review OK | Latency | Mismatches / Notes |")
    lines.append("| --- | --- | --- | ---: | ---: | :---: | ---: | --- |")
    for s in summaries:
        for r in s.case_results:
            if r.error:
                note = f"ERROR: {r.error[:90]}"
            else:
                misses = [
                    f"{fs.field_name} (exp={fs.expected}, got={fs.actual})"
                    for fs in r.field_scores
                    if not fs.matched
                ]
                note = "; ".join(misses) if misses else "Exact match"
            review_mark = "YES" if r.human_review_correct else "NO"
            lines.append(
                f"| `{r.case_id}` | `{r.model}` | {r.input_mode} | "
                f"{r.field_accuracy_pct:.1f}% | {r.flag_recall_pct:.1f}% | "
                f"{review_mark} | {r.latency_ms} ms | {note} |"
            )

    if len(summaries) >= 2:
        best_acc = max(summaries, key=lambda x: (x.avg_field_accuracy_pct, -x.avg_latency_ms))
        fastest = min(summaries, key=lambda x: x.avg_latency_ms)
        cheapest = min(summaries, key=lambda x: x.cost_per_1000_leases_usd)
        lines.extend(
            [
                "",
                "## Takeaway",
                (
                    f"- **Accuracy leader:** `{best_acc.model}` ({best_acc.avg_field_accuracy_pct:.1f}% field accuracy, "
                    f"{best_acc.human_review_accuracy_pct:.1f}% human-review accuracy)."
                ),
                (
                    f"- **Speed & cost leader:** `{fastest.model}` avg `{fastest.avg_latency_ms} ms`; "
                    f"`{cheapest.model}` est. `${cheapest.cost_per_1000_leases_usd:.4f}` per 1,000 leases."
                ),
            ]
        )

    return "\n".join(lines)
