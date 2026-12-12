"""CLI runner for benchmarking LeaseLens models against golden_leases.json."""

import argparse
import json
from pathlib import Path

from lease_lens.evaluator import (
    CaseEvalResult,
    evaluate_model,
    format_markdown_report,
    load_golden_cases,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_model_spec(spec: str) -> tuple[str, str | None]:
    if ":" in spec:
        provider, model = spec.split(":", 1)
        return provider.strip().lower(), model.strip() or None
    return spec.strip().lower(), None


def _print_case_progress(idx: int, total: int, res: CaseEvalResult) -> None:
    status = f"{res.field_accuracy_pct:.1f}%" if res.schema_valid else "FAILED"
    print(
        f"  [{idx}/{total}] {res.case_id:<30} mode={res.input_mode:<8} "
        f"acc={status:<7} flags={res.flag_recall_pct:.0f}% ({res.latency_ms}ms)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark LeaseLens models on golden lease cases.")
    parser.add_argument("--golden", default="evals/golden_leases.json", help="Path to golden cases JSON")
    parser.add_argument(
        "--models",
        nargs="+",
        default=["mock:mock-lease-v1"],
        help="One or more provider:model specs (e.g. gemini:gemini-3.5-flash-lite gemini:gemini-3.5-flash)",
    )
    parser.add_argument("--delay", type=float, default=1.5, help="Delay in seconds between live API calls")
    parser.add_argument("--save-md", default=None, help="Optional path to save Markdown benchmark report")
    parser.add_argument("--save-json", default=None, help="Optional path to save raw JSON results")
    args = parser.parse_args()

    golden_path = REPO_ROOT / args.golden
    cases = load_golden_cases(golden_path)
    summaries = []

    for spec in args.models:
        provider, model = _parse_model_spec(spec)
        print(f"\nRunning benchmark for {provider}:{model or 'default'} ({len(cases)} cases)...")
        summary = evaluate_model(
            golden_cases=cases,
            repo_root=REPO_ROOT,
            provider=provider,
            model=model,
            delay_seconds=args.delay,
            on_case_done=_print_case_progress,
        )
        summaries.append(summary)

    report_md = format_markdown_report(summaries)
    print("\n" + report_md)

    if args.save_md:
        md_path = REPO_ROOT / args.save_md
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(report_md + "\n", encoding="utf-8")
        print(f"\nSaved Markdown report to {md_path}")

    if args.save_json:
        json_path = REPO_ROOT / args.save_json
        json_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [s.model_dump() for s in summaries]
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Saved JSON results to {json_path}")


if __name__ == "__main__":
    main()
