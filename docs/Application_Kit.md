# LeaseLens — Application Kit for Perfecter AI

Use this kit once you push `lease-lens` to GitHub and (optionally) deploy it on Render.

---

## 1. Tailored Resume Project Entry (Copy-Paste Ready)

**LeaseLens — AI-Native Commercial Lease Extraction, Auditing & MCP Agent Harness** | *Python, FastAPI, React, Pydantic v2, PyMuPDF, SQLite, MCP, Docker*  
*GitHub:* `<YOUR_GITHUB_URL>` | *Live Demo:* `<YOUR_LIVE_DEMO_URL>`
- Built an end-to-end Commercial Real Estate (CRE) lease analyzer that parses multi-page digital PDFs (preserving rent tables as Markdown via `pymupdf4llm`) and automatically routes sparse/scanned pages (`<40 chars`) to 150-DPI PNG Vision extraction.
- Eliminated schema-forced hallucinations discovered on real 5-page and 27-page blank templates by designing nullable Pydantic v2 contracts, page-number citations, and 8 deterministic Python audit guardrails (`RENT_MATH_MISMATCH`, `UNCAPPED_CAM`, `BLANK_TEMPLATE`, `LANDLORD_EARLY_TERMINATION`).
- Built a bounded 4-tool SQLite portfolio agent (`max_steps=5`) with trace logging (`lease_runs` & `agent_traces`), an automated 6-case evaluation harness (`gemini-3.5-flash-lite` vs. `gemini-3.5-flash`: **100% field accuracy & flag recall**, **5.5x faster** avg latency, **4.2x lower cost** at **$0.99 / 1,000 leases**), and an official Python **MCP server** (`Tools`, `Resources`, `Prompts`) plus custom `AGENTS.md` / `SKILL.md` workflows.
- Packaged with FastAPI + React UI, multi-stage `Dockerfile`, and GitHub Actions CI/CD (`21` automated `pytest` checks, `pip-audit` with 0 CVEs, and `Trivy` image scanning).

### Tailored Technical Skills Block
- **Languages & Frameworks:** Python 3.12, FastAPI, Pydantic v2, React, SQL (SQLite), REST APIs
- **AI-Native & LLM Engineering:** OpenAI & Anthropic SDKs, Structured Outputs, Tool/Function Calling, Model Context Protocol (`MCPServer`), Vision/PDF Extraction (`PyMuPDF`), Evaluation Suites, `AGENTS.md` & `SKILL.md` Workflows (Antigravity, Claude Code, Cursor)
- **DevOps & Security:** Git, GitHub Actions CI/CD, Multi-stage Docker, `uv`, `pytest`, `pip-audit`, `Trivy`

---

## 2. Application Email Draft (`jobs@perfecter.ai`)

**To:** `jobs@perfecter.ai`  
**Subject:** `Junior Software Engineer, AI-Native Development`  
**Attachment:** Your updated Resume PDF

> Hi Perfecter AI Team,
>
> I am applying for the **Junior Software Engineer, AI-Native Development** role in Chennai.
>
> Rather than just listing tutorials, I built and tested **LeaseLens** — an end-to-end Commercial Real Estate lease extraction and audit harness designed specifically around messy multi-page contracts:
> - **GitHub Repo:** `<YOUR_GITHUB_URL>`
> - **Live Demo:** `<YOUR_LIVE_DEMO_URL>`
>
> **What it demonstrates:**
> - **Hybrid PDF & Vision Pipeline:** Extracts Markdown tables from digital leases and routes scanned pages to PNG Vision, with nullable Pydantic v2 schemas and page-level citations (tested on synthetic traps plus real 5–27 page templates).
> - **Agent Harness & Deterministic Guardrails:** 8 Python audit rules (catching rent math mismatches, uncapped CAM, blank templates, and early termination clauses), SQLite trace logging, and a bounded 4-tool portfolio Q&A agent.
> - **Measured Evals:** Automated benchmark across 6 golden cases comparing `gemini-3.5-flash-lite` vs. `gemini-3.5-flash` (**100% accuracy**, **5.5x lower latency**, **$0.99 / 1,000 leases**).
> - **MCP + AI-Native Workflows & CI/CD:** Python `MCPServer` (`stdio`), `AGENTS.md` + reusable `SKILL.md` skills, FastAPI + React UI, Docker, and GitHub Actions (`21` `pytest` tests, `pip-audit`, `Trivy`).
>
> I would love to walk through the architecture and trade-offs in a technical conversation. Thank you for your time!
>
> Best regards,  
> **Pawan**  
> `<YOUR_PHONE_NUMBER>` | `<YOUR_LINKEDIN_OR_PORTFOLIO>`

---

## 3. 5-Minute GitHub Push & Free Live Render Deploy

### A. Push to GitHub (PowerShell inside `C:\Users\chppw\Projects\lease-lens`)
1. Create a new empty repository named `lease-lens` on [github.com/new](https://github.com/new) (do **not** add a README or .gitignore there since you already have them).
2. Run these commands (replace with your real name, GitHub email, and repo URL):
   ```powershell
   git config user.name "Your Name"
   git config user.email "your-github-email@example.com"
   git status --short     # Verify .env and data/lease_lens.db are NOT listed!
   git add .
   git commit -m "Build LeaseLens end-to-end CRE lease agent harness (M1-M6)"
   git remote add origin https://github.com/<YOUR_USERNAME>/lease-lens.git
   git push -u origin main
   ```
3. Open the **Actions** tab on GitHub to watch `pytest`, `pip-audit`, and `Trivy` turn green!

### B. Free Live Web Deploy on Render (`render.yaml` is already included!)
1. Sign in at [dashboard.render.com](https://dashboard.render.com) with GitHub.
2. Click **New + → Blueprint** (or **Web Service → Docker**) and select your `lease-lens` repo.
3. Render automatically reads `render.yaml`. When prompted, paste your `GEMINI_API_KEY` (leave `LLM_PROVIDER=gemini` or set `mock` if you want zero quota usage on public clicks).
4. Once deployed (~3–5 mins), copy your `https://lease-lens-xxxx.onrender.com` URL into your resume and application email!
