# LeaseLens (`CLAUDE.md`)

See [AGENTS.md](./AGENTS.md) for the full architecture map and engineering invariants.

## Quick Commands
- Run tests (`$0` offline): `uv run pytest -v`
- Run offline golden eval: `uv run python evals/run_eval.py`
- Launch MCP server (`stdio`): `uv run lease-lens-mcp`

## Critical Guardrails
- Keep `LeaseExtraction` fields nullable in `src/lease_lens/schemas.py` so blank templates return `null` instead of fabricated numbers.
- Keep `use_ocr=False` in `src/lease_lens/pdf_loader.py` and never write to stdout in `src/lease_lens/mcp_server.py` (protects MCP `stdio` JSON-RPC framing).
- Never read, log, or print `.env` or API keys.
- Use the repo skills in `.agents/skills/` when adding audit rules (`add-audit-rule`) or running model benchmarks (`run-lease-evals`).
