"""Python MCP server exposing LeaseLens tools, resources, and prompts over stdio."""

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from lease_lens.agent import analyze_and_store
from lease_lens.evaluator import evaluate_model, format_markdown_report, load_golden_cases
from lease_lens.pdf_loader import estimate_tokens, load_pdf
from lease_lens.schemas import LeaseExtraction
from lease_lens.trace_store import DEFAULT_DB_PATH, TraceStore

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

mcp = MCPServer("lease-lens")


def _resolve_path(path_str: str) -> Path:
    """Resolve relative paths against the repository root for MCP clients."""
    candidate = Path(path_str)
    if candidate.is_absolute():
        return candidate
    return REPO_ROOT / candidate


@mcp.tool()
def inspect_pdf(pdf_path: str) -> dict[str, Any]:
    """Inspect a lease PDF for page count, sparse/scanned pages (needs_ocr), and token estimate."""
    resolved = _resolve_path(pdf_path)
    doc = load_pdf(resolved)
    total_tokens = sum(estimate_tokens(p.markdown or p.text) for p in doc.pages)
    return {
        "file_name": doc.file_name,
        "file_path": doc.file_path,
        "page_count": doc.page_count,
        "needs_ocr_pages": doc.needs_ocr_pages,
        "estimated_tokens": total_tokens,
        "pages": [
            {
                "page_number": p.page_number,
                "char_count": p.char_count,
                "needs_ocr": p.needs_ocr,
            }
            for p in doc.pages
        ],
    }


@mcp.tool()
def analyze_lease(
    pdf_path: str,
    provider: str | None = None,
    model: str | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Extract structured lease terms, run deterministic audit rules, and store the run in SQLite."""
    resolved_pdf = _resolve_path(pdf_path)
    resolved_db = _resolve_path(db_path) if db_path else _resolve_path(str(DEFAULT_DB_PATH))
    record = analyze_and_store(
        resolved_pdf,
        provider=provider,
        model=model,
        db_path=resolved_db,
    )
    return record.model_dump(mode="json")


@mcp.tool()
def list_analyzed_leases(limit: int = 20, db_path: str | None = None) -> dict[str, Any]:
    """List the latest stored analysis record per unique lease PDF in SQLite."""
    resolved_db = _resolve_path(db_path) if db_path else _resolve_path(str(DEFAULT_DB_PATH))
    store = TraceStore(resolved_db)
    latest_by_file: dict[str, Any] = {}
    for rec in store.list_runs(limit=max(limit * 3, 50)):
        if rec.file_name not in latest_by_file:
            latest_by_file[rec.file_name] = {
                "file_name": rec.file_name,
                "tenant_name": rec.extraction.tenant_name,
                "currency": rec.extraction.currency,
                "base_monthly_rent": rec.extraction.base_monthly_rent_usd,
                "annual_base_rent": rec.extraction.annual_base_rent_usd,
                "is_blank_template": rec.extraction.is_blank_template,
                "needs_human_review": rec.audit.needs_human_review,
                "risk_score": rec.audit.risk_score,
                "summary": rec.audit.summary,
            }
        if len(latest_by_file) >= limit:
            break
    leases = list(latest_by_file.values())
    return {"count": len(leases), "leases": leases}


@mcp.tool()
def get_high_risk_leases(db_path: str | None = None) -> dict[str, Any]:
    """Return analyzed leases flagged with needs_human_review=True and their deterministic risk flags."""
    resolved_db = _resolve_path(db_path) if db_path else _resolve_path(str(DEFAULT_DB_PATH))
    store = TraceStore(resolved_db)
    leases = [
        {
            "file_name": rec.file_name,
            "tenant_name": rec.extraction.tenant_name,
            "risk_score": rec.audit.risk_score,
            "summary": rec.audit.summary,
            "flags": [flag.model_dump(mode="json") for flag in rec.audit.flags],
            "missing_fields": rec.audit.missing_fields,
        }
        for rec in store.get_high_risk_runs()
    ]
    return {"count": len(leases), "leases": leases}


@mcp.tool()
def run_golden_eval(
    provider: str = "mock",
    model: str | None = None,
    golden_path: str = "evals/golden_leases.json",
) -> dict[str, Any]:
    """Run the LeaseLens evaluation suite across golden_leases.json and return metrics + Markdown report."""
    cases = load_golden_cases(_resolve_path(golden_path))
    summary = evaluate_model(
        golden_cases=cases,
        repo_root=REPO_ROOT,
        provider=provider,
        model=model,
        delay_seconds=1.5 if provider != "mock" else 0.0,
    )
    return {
        "summary": summary.model_dump(mode="json"),
        "markdown_report": format_markdown_report([summary]),
    }


@mcp.resource("leaselens://schema/extraction")
def get_extraction_schema() -> str:
    """Return the Pydantic v2 JSON Schema enforced for every LeaseLens extraction."""
    return json.dumps(LeaseExtraction.model_json_schema(), indent=2)


@mcp.resource("leaselens://benchmarks/latest")
def get_latest_benchmark() -> str:
    """Return the latest saved model benchmark Markdown report."""
    report_path = REPO_ROOT / "evals" / "latest_benchmark.md"
    if report_path.exists():
        return report_path.read_text(encoding="utf-8")
    return (
        "No benchmark report found yet. Run:\n"
        "uv run python evals/run_eval.py --save-md evals/latest_benchmark.md"
    )


@mcp.prompt()
def executive_lease_brief(file_name: str) -> str:
    """Generate a structured 5-bullet CXO risk briefing prompt for a specific lease PDF."""
    return (
        f"Prepare an executive risk brief for '{file_name}' using the LeaseLens MCP tools.\n"
        "1. Check if the lease is already stored via list_analyzed_leases or get_high_risk_leases "
        "(or analyze it with analyze_lease if missing).\n"
        "2. Summarize in exactly 5 concise, jargon-free bullets for a non-technical CXO:\n"
        "   - Parties, premises, and term dates\n"
        "   - Monthly & computed annual rent (plus any stated vs. computed mismatch)\n"
        "   - Escalation & CAM cap exposure\n"
        "   - Renewal / early termination rights\n"
        "   - Final recommendation (Approve vs. Human Review Required) with risk score and page citations."
    )


def main() -> None:
    """Start the LeaseLens MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
