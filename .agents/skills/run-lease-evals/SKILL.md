---
name: run-lease-evals
description: >-
  Workflow for running LeaseLens model benchmarks against golden_leases.json
  (offline mock or live providers), diagnosing field mismatches or latency
  regressions, and refreshing benchmark markdown reports.
---

# Run LeaseLens Model Evaluations

Use this skill after changing prompts, schemas, PDF parsing, or audit rules, or when comparing candidate LLM models.

## Procedure

1. **Sanity-check offline first (`$0`):**
   ```powershell
   uv run pytest -v
   uv run python evals/run_eval.py
   ```
   Confirm `100.0%` schema pass, field accuracy, flag recall, and human-review accuracy in mock mode before spending live API quota.

2. **Run live model benchmark (when testing prompt/model changes):**
   ```powershell
   uv run python evals/run_eval.py --models gemini:gemini-3.5-flash-lite gemini:gemini-3.5-flash --delay 2.0 --save-md evals/latest_benchmark.md --save-json evals/latest_benchmark.json
   ```
   Keep `--delay 2.0` (or higher) between live calls to avoid free-tier rate limits.

3. **Inspect results and trade-offs:**
   - Check the **Per-Case Breakdown** table for any non-`"Exact match"` notes (`exp=...`, `got=...`).
   - Compare **Field Accuracy**, **Flag Recall**, **Avg & p95 Latency**, and **Est. Cost / 1k Leases**.
   - Never promote a model change that introduces fabricated values on blank templates (`05_real_indian_blank_template`, `06_real_ou_hangar_27p`).

4. **Update `README.md`:**
   - Refresh the Model Benchmark table in `README.md` with exact observed numbers when a new benchmark becomes the baseline.
