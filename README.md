---
title: LeaseLens
emoji: 🏢
colorFrom: green
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
---

# LeaseLens — CRE Lease Extraction & Audit Agent Harness

LeaseLens is an AI-native Commercial Real Estate (CRE) lease analyzer built milestone-by-milestone to demonstrate production-grade agent harness engineering: strict schemas, grounded PDF citations, deterministic audit guardrails, automated model evaluations, an MCP server, and a live web UI.

## Roadmap

- **Milestone 1 (Complete):** Project scaffold (`uv`), synthetic CRE lease PDF generator (`pymupdf`), page-aware PDF loader, and strict `pydantic` v2 data contracts.
- **Milestone 2 (Complete):** Multi-template & scanned sample PDFs, Markdown table extraction (`pymupdf4llm`), Vision PNG fallback, structured LLM extractor with retries, and token/cost telemetry.
- **Milestone 3 (Complete):** Anti-hallucination nullable schema for real blank templates, deterministic Python audit guardrails (`auditor.py`), SQLite trace store (`trace_store.py`), and bounded tool-calling portfolio agent (`agent.py`).
- **Milestone 4 (Complete):** Automated evaluation suite (`evals/golden_leases.json`, `evaluator.py`, `evals/run_eval.py`) benchmarking accuracy, latency, and cost across models.
- **Milestone 5 (Complete):** Python `MCPServer` (`mcp` v2 SDK) over `stdio` + AI-native repo instructions (`AGENTS.md`, `CLAUDE.md`) and reusable skills (`.agents/skills/`).
- **Milestone 6 (Complete):** FastAPI backend (`api.py`), executive React UI (`frontend/`), multi-stage `Dockerfile`, and GitHub Actions CI/CD (`pytest`, `pip-audit`, `Trivy`).

## Model Benchmark (6 Leases: Digital Tables, Vision Scans & Real 5p/27p Templates)

| Model | Schema Pass | Field Accuracy | Flag Recall | Human Review Acc | Avg Latency | p95 Latency | Est. Cost / 1k Leases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini/gemini-3.5-flash-lite` | 100.0% | 100.0% | 100.0% | 100.0% | 7846 ms | 19219 ms | $0.9918 |
| `gemini/gemini-3.5-flash` | 100.0% | 100.0% | 100.0% | 100.0% | 42902 ms | 50208 ms | $4.1962 |

**Recommendation:** Use `gemini-3.5-flash-lite` as the default production extractor. Because strict Pydantic validation + deterministic `auditor.py` guardrails offload arithmetic and risk checks to Python, `flash-lite` matches `flash` at **100.0% accuracy** while running **5.5x faster** and **4.2x cheaper** (`~$0.99` vs `$4.20` per 1,000 leases). Full per-case details live in [`evals/latest_benchmark.md`](evals/latest_benchmark.md).

## Web UI, Docker & CI/CD

```powershell
# Launch the full-stack FastAPI + React web app at http://localhost:8000
uv run lease-lens-web
```

- **Docker:** `docker build -t lease-lens .` then `docker run -p 8000:8000 -e LLM_PROVIDER=gemini -e GEMINI_API_KEY=... lease-lens`
- **CI/CD (`.github/workflows/ci.yml`):** Automatically runs `pytest`, `evals/run_eval.py`, `pip-audit` (Python dependency CVEs), and `Trivy` (Docker image vulnerability scan).
- **Azure Container Apps (Bicep + GitHub Actions):** Infrastructure-as-Code in [`infra/main.bicep`](infra/main.bicep) + automated CI/CD deploy in [`.github/workflows/deploy-azure.yml`](.github/workflows/deploy-azure.yml) (ACR + Log Analytics + 2 GiB Container App).
- **Free Cloud Deploy (Hugging Face Spaces — 16 GB RAM Free):** Auto-deploys from `main` via [`.github/workflows/deploy-hf.yml`](.github/workflows/deploy-hf.yml) using `sdk: docker` on port `8000` (set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` in Space Settings).

## MCP Server & AI-Native Skills

LeaseLens ships an official Python **Model Context Protocol (MCP)** server (`lease-lens-mcp`) so Claude Code, Cursor, Codex, or Antigravity can inspect PDFs, run audits, query SQLite history, and trigger benchmarks directly:

- **5 MCP Tools:** `inspect_pdf`, `analyze_lease`, `list_analyzed_leases`, `get_high_risk_leases`, `run_golden_eval`
- **2 MCP Resources:** `leaselens://schema/extraction`, `leaselens://benchmarks/latest`
- **1 MCP Prompt:** `executive_lease_brief`
- **Setup:** Copy [`mcp_config.example.json`](mcp_config.example.json) into your agent's MCP config, or launch manually with `uv run lease-lens-mcp`.
- **Custom Coding-Agent Harness:** See [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), and `.agents/skills/` (`add-audit-rule` and `run-lease-evals`).

## CLI Quickstart

```powershell
# Generate all 4 sample CRE lease PDFs (including rent table + scanned PDF)
uv run python scripts/generate_sample_leases.py

# Run all 21 offline unit, API & MCP integration tests (Milestones 1–6)
uv run pytest -v

# Analyze a lease end-to-end (extract + audit + save to SQLite)
uv run python -m lease_lens.agent analyze data/sample_leases/02_retail_lease_uncapped_cam.pdf
uv run python -m lease_lens.agent analyze data/sample_leases/03_warehouse_lease_math_anomaly.pdf

# View stored runs & query the tool-calling portfolio agent
uv run python -m lease_lens.agent history
uv run python -m lease_lens.agent ask "Which analyzed leases need human review and why?"

# Run offline mock benchmark or live 2-model benchmark
uv run python evals/run_eval.py
uv run python evals/run_eval.py --models gemini:gemini-3.5-flash-lite gemini:gemini-3.5-flash --delay 2.0 --save-md evals/latest_benchmark.md
```
