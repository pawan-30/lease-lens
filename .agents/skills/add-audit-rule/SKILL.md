---
name: add-audit-rule
description: >-
  Step-by-step workflow for adding a new deterministic Commercial Real Estate
  audit rule to LeaseLens (auditor.py), including blank-template guards, LLM
  flag deduplication, unit tests, and golden eval updates.
---

# Add Deterministic CRE Audit Rule

Use this skill whenever adding a new deterministic compliance, math, or risk check to `src/lease_lens/auditor.py`.

## Procedure

1. **Design the rule contract:**
   - Pick a clear `UPPER_SNAKE_CASE` code (e.g., `HOLDOVER_PENALTY`, `MISSING_SECURITY_DEPOSIT`).
   - Choose severity (`high` = 30 pts and triggers `needs_human_review=True`; `medium` = 15 pts; `low` = 5 pts).
2. **Implement in `src/lease_lens/auditor.py`:**
   - Guard clause-level checks with `if not is_blank:` so unfilled templates do not trigger false-positive clause warnings.
   - Use `_find_page(doc, ...)` to attach a 1-based `page_number` when matching text in `LoadedDocument`.
   - Add any synonymous LLM flag code to `code_aliases` so deterministic and LLM flags never double-count the same risk.
3. **Write a deterministic unit test (strip LLM flags):**
   - In `tests/test_milestone3.py` (or the relevant test file), clone a `LeaseExtraction` with `risk_flags=[]` and assert `audit_lease(...)` still catches your new rule purely in Python.
4. **Update golden cases if applicable:**
   - If the new rule applies to an existing fixture in `evals/golden_leases.json`, add its code to `expected_required_flags`.
5. **Verify:**
   - Run `uv run pytest -v` and `uv run python evals/run_eval.py` and confirm 100% pass.
