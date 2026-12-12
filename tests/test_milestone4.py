"""Unit tests for Milestone 4: evaluation scoring, golden mock benchmark, and error handling."""

from pathlib import Path

from lease_lens.evaluator import (
    evaluate_case,
    evaluate_model,
    format_markdown_report,
    load_golden_cases,
    values_match,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_values_match_normalization() -> None:
    assert values_match("Apex Tech   Solutions LLC", "  apex tech solutions llc ")
    assert values_match(42500.0, 42500)
    assert values_match(42500.0, 42500.005)
    assert values_match(False, False)
    assert not values_match(False, 0)
    assert not values_match(None, "Something")
    assert values_match(None, None)


def test_evaluate_model_mock_all_golden_cases() -> None:
    cases = load_golden_cases(REPO_ROOT / "evals" / "golden_leases.json")
    summary = evaluate_model(cases, repo_root=REPO_ROOT, provider="mock", model="mock-lease-v1")

    assert summary.cases_run == 6
    assert summary.schema_pass_rate_pct == 100.0
    assert summary.avg_field_accuracy_pct == 100.0
    assert summary.avg_flag_recall_pct == 100.0
    assert summary.human_review_accuracy_pct == 100.0

    report = format_markdown_report([summary])
    assert "Model Benchmark Comparison" in report
    assert "mock-lease-v1" in report
    assert "06_real_ou_hangar_27p" in report


def test_evaluate_case_handles_failure_gracefully(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise ValueError("simulated extraction failure")

    monkeypatch.setattr("lease_lens.evaluator.extract_lease", boom)
    cases = load_golden_cases(REPO_ROOT / "evals" / "golden_leases.json")
    res = evaluate_case(cases[0], repo_root=REPO_ROOT, provider="mock")

    assert res.schema_valid is False
    assert res.field_accuracy_pct == 0.0
    assert res.error is not None and "simulated extraction failure" in res.error
