# LeaseLens Agent Instructions (`AGENTS.md`)

LeaseLens is an AI-native Commercial Real Estate (CRE) lease extraction, auditing, and evaluation harness built with Python 3.12, Pydantic v2, PyMuPDF, SQLite, and MCP (`MCPServer`).

## Architecture Map
- `src/lease_lens/schemas.py` — Pydantic v2 data contracts (`LoadedDocument`, `LeaseExtraction`, `AuditReport`, `AnalysisRecord`, `AgentRunResult`).
- `src/lease_lens/pdf_loader.py` — Page-by-page PDF reader, `pymupdf4llm` Markdown table extraction (`use_ocr=False`), `needs_ocr` (<40 chars) detection, 150-DPI PNG rendering, and token estimator.
- `src/lease_lens/llm_client.py` — Multi-provider LLM adapter (`mock`, `gemini`, `groq`, `openai`, `anthropic`) with token/cost tracking, Gemini `thought_signature` forwarding, and transient `429`/`503` retries.
- `src/lease_lens/extractor.py` — Enforces `MAX_MARKDOWN_TOKENS = 60_000`, routes `markdown` vs `vision` vs `hybrid`, embeds JSON Schema, and retries once on Pydantic `ValidationError`.
- `src/lease_lens/auditor.py` — Deterministic Python audit rules (zero LLM calls): blank templates, missing required fields, rent math mismatch, uncapped CAM, early termination, renewal notice, high escalation.
- `src/lease_lens/trace_store.py` — SQLite persistence (`data/lease_lens.db`) for `lease_runs` and `agent_traces`.
- `src/lease_lens/agent.py` — Bounded 4-tool portfolio agent (`max_steps=5`) + CLI (`analyze`, `history`, `ask`).
- `src/lease_lens/evaluator.py` & `evals/run_eval.py` — Automated model benchmark against `evals/golden_leases.json`.
- `src/lease_lens/mcp_server.py` — Python `MCPServer` (`mcp` v2 SDK) exposing tools, resources, and prompts over `stdio`.
- `src/lease_lens/api.py` & `frontend/` — FastAPI REST backend and React UI serving on `http://localhost:8000` (`uv run lease-lens-web`).

## Engineering Invariants (Never Break These)
1. **Anti-hallucination nulls:** Keep core `LeaseExtraction` fields nullable (`None` when missing). Never convert missing fields back into required non-null fields, or LLMs will invent values on blank templates.
2. **Deterministic guardrails stay in Python:** Rent math (`monthly * 12` vs `stated_annual_rent_usd`), blank-template detection, and risk scoring must live in `auditor.py` rather than relying solely on LLM `risk_flags`.
3. **Protect MCP `stdio` framing:** Never add `print(...)` calls to stdout in `mcp_server.py` or library code it imports, and keep `use_ocr=False` in `pymupdf4llm.to_markdown(...)` so C/parser banners do not corrupt JSON-RPC messages.
4. **Protect secrets:** Never read, print, commit, or log `.env` or API keys.

## Standard Commands
```powershell
uv run pytest -v                                                     # Run all unit & MCP integration tests ($0 offline)
uv run python evals/run_eval.py                                      # Offline mock eval across golden_leases.json
uv run python -m lease_lens.agent analyze <pdf_path>                 # Extract + audit + save to SQLite
uv run python -m lease_lens.agent ask "Which leases need review?"    # Query SQLite portfolio via tool-calling agent
uv run lease-lens-mcp                                                # Launch MCP server over stdio
uv run lease-lens-web                                                # Launch FastAPI + React UI on :8000
```

## Repo Skills (`.agents/skills/`)
- `.agents/skills/add-audit-rule/SKILL.md` — Procedure for adding a new deterministic CRE audit rule with tests.
- `.agents/skills/run-lease-evals/SKILL.md` — Procedure for running offline/live benchmarks and updating reports.
