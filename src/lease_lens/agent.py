"""End-to-end lease analysis runner and bounded tool-calling portfolio agent."""

import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lease_lens.auditor import audit_lease
from lease_lens.extractor import extract_lease
from lease_lens.llm_client import call_llm_with_tools
from lease_lens.pdf_loader import load_pdf
from lease_lens.schemas import AgentRunResult, AgentStep, AnalysisRecord
from lease_lens.trace_store import DEFAULT_DB_PATH, TraceStore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def analyze_and_store(
    pdf_path: str | Path,
    provider: str | None = None,
    model: str | None = None,
    db_path: str | Path | None = None,
) -> AnalysisRecord:
    """Load a PDF, extract terms via LLM, audit deterministically, and save to SQLite."""
    doc = load_pdf(pdf_path)
    ext_result = extract_lease(pdf_path, provider=provider, model=model)
    audit = audit_lease(ext_result.extraction, doc=doc)

    record = AnalysisRecord(
        run_id=str(uuid.uuid4()),
        timestamp_utc=_utc_now_iso(),
        file_name=doc.file_name,
        file_path=doc.file_path,
        extraction=ext_result.extraction,
        metrics=ext_result.metrics,
        audit=audit,
    )
    store = TraceStore(db_path or DEFAULT_DB_PATH)
    store.save_run(record)
    return record


AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "analyze_lease_pdf",
            "description": "Extract, audit, and store a lease PDF file in SQLite.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pdf_path": {
                        "type": "string",
                        "description": "Path to the PDF file to analyze.",
                    }
                },
                "required": ["pdf_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_analyzed_leases",
            "description": "List analyzed leases stored in SQLite with tenant, rent, risk score, and review flag.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_lease_details",
            "description": "Get full extracted terms, citations, and audit flags for a specific PDF filename.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_name": {
                        "type": "string",
                        "description": "Exact PDF filename, e.g. 02_retail_lease_uncapped_cam.pdf.",
                    }
                },
                "required": ["file_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_high_risk_leases",
            "description": "Return all analyzed leases flagged with needs_human_review=True and their risk flags.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

AGENT_SYSTEM_PROMPT = (
    "You are LeaseLens Portfolio Assistant, an AI-native Commercial Real Estate analyst. "
    "Always use the provided tools to inspect analyzed lease records in SQLite before answering. "
    "Cite exact filenames, numbers, and audit risk codes from tool observations. Never guess."
)


class LeasePortfolioAgent:
    """Bounded tool-calling agent over analyzed leases stored in SQLite."""

    def __init__(
        self,
        db_path: str | Path = DEFAULT_DB_PATH,
        provider: str | None = None,
        model: str | None = None,
        max_steps: int = 5,
    ) -> None:
        self.store = TraceStore(db_path)
        self.provider = provider
        self.model = model
        self.max_steps = max_steps

    def _run_tool(self, name: str, args: dict[str, Any]) -> str:
        try:
            if name == "analyze_lease_pdf":
                rec = analyze_and_store(
                    args["pdf_path"],
                    provider=self.provider,
                    model=self.model,
                    db_path=self.store.db_path,
                )
                return rec.model_dump_json()

            if name == "list_analyzed_leases":
                latest: dict[str, AnalysisRecord] = {}
                for rec in self.store.list_runs(limit=200):
                    if rec.file_name not in latest:
                        latest[rec.file_name] = rec
                summary_rows = [
                    {
                        "file_name": r.file_name,
                        "tenant_name": r.extraction.tenant_name,
                        "currency": r.extraction.currency,
                        "base_monthly_rent": r.extraction.base_monthly_rent_usd,
                        "annual_base_rent": r.extraction.annual_base_rent_usd,
                        "is_blank_template": r.extraction.is_blank_template,
                        "needs_human_review": r.audit.needs_human_review,
                        "risk_score": r.audit.risk_score,
                        "summary": r.audit.summary,
                    }
                    for r in latest.values()
                ]
                return json.dumps(summary_rows)

            if name == "get_lease_details":
                rec = self.store.get_latest_by_file(args["file_name"])
                if rec is None:
                    return json.dumps({"error": f"No record found for {args['file_name']}"})
                return rec.model_dump_json()

            if name == "get_high_risk_leases":
                high_risk = self.store.get_high_risk_runs()
                rows = [
                    {
                        "file_name": r.file_name,
                        "tenant_name": r.extraction.tenant_name,
                        "risk_score": r.audit.risk_score,
                        "summary": r.audit.summary,
                        "flags": [f.model_dump() for f in r.audit.flags],
                        "missing_fields": r.audit.missing_fields,
                    }
                    for r in high_risk
                ]
                return json.dumps(rows)

            return json.dumps({"error": f"Unknown tool: {name}"})
        except Exception as exc:  # noqa: BLE001 - return clean observation so agent can recover
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

    def ask(self, question: str) -> AgentRunResult:
        """Run the bounded tool loop to answer a portfolio question and log the trace."""
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]
        steps: list[AgentStep] = []
        total_tokens = 0
        total_latency_ms = 0
        used_provider = self.provider or "mock"
        used_model = self.model or "unknown"
        final_answer = "Reached max_steps limit without producing a final answer."

        for step_num in range(1, self.max_steps + 1):
            turn = call_llm_with_tools(
                messages=messages,
                tools=AGENT_TOOLS,
                provider=self.provider,
                model=self.model,
            )
            used_provider = turn.provider
            used_model = turn.model
            total_tokens += turn.input_tokens + turn.output_tokens
            total_latency_ms += turn.latency_ms

            if not turn.tool_calls:
                final_answer = turn.content or final_answer
                steps.append(
                    AgentStep(
                        step_number=step_num,
                        action="final_answer",
                        observation_preview=final_answer[:160],
                        latency_ms=turn.latency_ms,
                    )
                )
                break

            serialized_calls = []
            for tc in turn.tool_calls:
                call_dict: dict[str, Any] = {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments),
                    },
                }
                if tc.extra_content is not None:
                    call_dict["extra_content"] = tc.extra_content
                serialized_calls.append(call_dict)

            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": turn.content,
                "tool_calls": serialized_calls,
            }
            messages.append(assistant_msg)

            for tc in turn.tool_calls:
                t0 = time.perf_counter()
                obs = self._run_tool(tc.name, tc.arguments)
                tool_ms = int((time.perf_counter() - t0) * 1000)
                total_latency_ms += tool_ms
                steps.append(
                    AgentStep(
                        step_number=step_num,
                        action="tool_call",
                        tool_name=tc.name,
                        tool_args=tc.arguments,
                        observation_preview=obs[:200],
                        latency_ms=turn.latency_ms + tool_ms,
                    )
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": obs,
                    }
                )

        result = AgentRunResult(
            trace_id=str(uuid.uuid4()),
            timestamp_utc=_utc_now_iso(),
            question=question,
            answer=final_answer,
            steps=steps,
            provider=used_provider,
            model=used_model,
            total_tokens=total_tokens,
            total_latency_ms=total_latency_ms,
        )
        self.store.save_agent_trace(result)
        return result


def _print_record(rec: AnalysisRecord) -> None:
    ext = rec.extraction
    m = rec.metrics
    a = rec.audit
    print(f"=== {rec.file_name} (run_id={rec.run_id[:8]}) ===")
    print(
        f"Tenant: {ext.tenant_name or 'N/A'} | Currency: {ext.currency or 'N/A'} | "
        f"Blank Template: {ext.is_blank_template}"
    )
    print(
        f"Monthly Rent: {ext.base_monthly_rent_usd if ext.base_monthly_rent_usd is not None else 'N/A'} | "
        f"Computed Annual: {ext.annual_base_rent_usd if ext.annual_base_rent_usd is not None else 'N/A'} | "
        f"Stated Annual: {ext.stated_annual_rent_usd if ext.stated_annual_rent_usd is not None else 'N/A'}"
    )
    print(
        f"Metrics: provider={m.provider}, model={m.model}, mode={m.input_mode}, "
        f"tokens={m.input_tokens}/{m.output_tokens}, latency={m.latency_ms}ms, cost=${m.estimated_cost_usd:.6f}"
    )
    print(f"Audit:   needs_human_review={a.needs_human_review} | risk_score={a.risk_score}/100")
    print(f"Summary: {a.summary}")
    for flag in a.flags:
        page_info = f"p.{flag.page_number}" if flag.page_number else "doc"
        print(f"  - [{flag.severity.upper()}] {flag.code} ({page_info}): {flag.message}")


def _main() -> None:
    parser = argparse.ArgumentParser(description="LeaseLens Audit & Portfolio Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Extract, audit, and store a PDF lease")
    p_analyze.add_argument("pdf_path", help="Path to PDF file")
    p_analyze.add_argument("--provider", default=None)
    p_analyze.add_argument("--model", default=None)
    p_analyze.add_argument("--db", default=None)

    p_ask = sub.add_parser("ask", help="Ask the tool-calling agent across stored leases")
    p_ask.add_argument("question", help="Question to ask")
    p_ask.add_argument("--provider", default=None)
    p_ask.add_argument("--model", default=None)
    p_ask.add_argument("--db", default=None)

    p_hist = sub.add_parser("history", help="Show analyzed leases stored in SQLite")
    p_hist.add_argument("--db", default=None)

    args = parser.parse_args()

    if args.command == "analyze":
        rec = analyze_and_store(
            args.pdf_path,
            provider=args.provider,
            model=args.model,
            db_path=args.db,
        )
        _print_record(rec)
    elif args.command == "ask":
        agent = LeasePortfolioAgent(
            db_path=args.db or DEFAULT_DB_PATH,
            provider=args.provider,
            model=args.model,
        )
        res = agent.ask(args.question)
        print(f"=== Agent Trace {res.trace_id[:8]} ({res.provider}/{res.model}) ===")
        for step in res.steps:
            if step.tool_name:
                print(f"  Step {step.step_number}: tool={step.tool_name}({step.tool_args}) [{step.latency_ms}ms]")
            else:
                print(f"  Step {step.step_number}: {step.action} [{step.latency_ms}ms]")
        print("\nAnswer:\n" + res.answer)
    elif args.command == "history":
        store = TraceStore(args.db or DEFAULT_DB_PATH)
        runs = store.list_runs()
        if not runs:
            print("No analyzed leases stored yet.")
            return
        for rec in runs:
            print(
                f"{rec.timestamp_utc[:19]}Z | {rec.file_name:<42} | "
                f"review={str(rec.audit.needs_human_review):<5} | score={rec.audit.risk_score:>3} | "
                f"tenant={rec.extraction.tenant_name or 'N/A'}"
            )


if __name__ == "__main__":
    _main()
