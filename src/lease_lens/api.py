"""FastAPI backend serving LeaseLens extraction, audits, portfolio agent, and React UI."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from lease_lens.agent import LeasePortfolioAgent, analyze_and_store
from lease_lens.trace_store import DEFAULT_DB_PATH, TraceStore

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data"
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB upload guardrail


class AnalyzeSampleRequest(BaseModel):
    """Request body for analyzing a built-in sample or real PDF under data/."""

    sample_path: str = Field(min_length=1)
    provider: str | None = None
    model: str | None = None


class AskPortfolioRequest(BaseModel):
    """Request body for querying the tool-calling portfolio agent."""

    question: str = Field(min_length=1)
    provider: str | None = None
    model: str | None = None


def _resolve_safe_data_path(rel_path: str) -> Path:
    """Ensure sample paths stay strictly inside data/ and point to an existing .pdf."""
    candidate = (REPO_ROOT / rel_path).resolve()
    data_root = DATA_DIR.resolve()
    try:
        candidate.relative_to(data_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Invalid PDF path outside data/ directory."
        ) from exc
    if candidate.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Only .pdf files are supported.")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"PDF not found: {rel_path}")
    return candidate


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Construct the FastAPI app with an injectable SQLite path for clean testing."""
    resolved_db = Path(db_path) if db_path else REPO_ROOT / DEFAULT_DB_PATH
    app = FastAPI(
        title="LeaseLens API",
        version="0.1.0",
        description="AI-native CRE lease extraction, deterministic auditing, and portfolio agent API.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": "0.1.0",
            "default_provider": os.getenv("LLM_PROVIDER", "mock"),
        }

    @app.get("/api/samples")
    def list_samples() -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for group, folder in [("sample", "sample_leases"), ("real", "real_leases")]:
            target_dir = DATA_DIR / folder
            if not target_dir.exists():
                continue
            for pdf in sorted(target_dir.glob("*.pdf")):
                items.append(
                    {
                        "name": pdf.name,
                        "path": f"data/{folder}/{pdf.name}",
                        "group": group,
                        "size_kb": round(pdf.stat().st_size / 1024, 1),
                    }
                )
        return items

    @app.post("/api/analyze/sample")
    def analyze_sample(req: AnalyzeSampleRequest) -> dict[str, Any]:
        pdf_path = _resolve_safe_data_path(req.sample_path)
        record = analyze_and_store(
            pdf_path,
            provider=req.provider,
            model=req.model,
            db_path=resolved_db,
        )
        return record.model_dump(mode="json")

    @app.post("/api/analyze/upload")
    async def analyze_upload(
        file: UploadFile = File(...),
        provider: str | None = Form(None),
        model: str | None = Form(None),
    ) -> dict[str, Any]:
        raw_name = Path(file.filename or "uploaded_lease.pdf").name
        if not raw_name.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Uploaded file must be a .pdf.")

        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413, detail="Uploaded PDF exceeds 15 MB limit."
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_pdf = Path(tmp_dir) / raw_name
            tmp_pdf.write_bytes(content)
            record = analyze_and_store(
                tmp_pdf,
                provider=provider or None,
                model=model or None,
                db_path=resolved_db,
            )
        return record.model_dump(mode="json")

    @app.get("/api/leases")
    def list_leases() -> dict[str, Any]:
        store = TraceStore(resolved_db)
        all_runs = store.list_runs(limit=200)
        latest_by_file: dict[str, Any] = {}
        for rec in all_runs:
            if rec.file_name not in latest_by_file:
                latest_by_file[rec.file_name] = rec.model_dump(mode="json")

        total_cost = round(
            sum(rec.metrics.estimated_cost_usd for rec in all_runs), 6
        )
        return {
            "count": len(latest_by_file),
            "total_runs": len(all_runs),
            "total_estimated_cost_usd": total_cost,
            "leases": list(latest_by_file.values()),
        }

    @app.get("/api/benchmarks")
    def get_benchmarks() -> dict[str, Any]:
        bench_path = REPO_ROOT / "evals" / "latest_benchmark.json"
        if not bench_path.exists():
            return {"available": False, "models": []}
        data = json.loads(bench_path.read_text(encoding="utf-8"))
        return {"available": True, "models": data}

    @app.post("/api/ask")
    def ask_portfolio(req: AskPortfolioRequest) -> dict[str, Any]:
        agent = LeasePortfolioAgent(
            db_path=resolved_db,
            provider=req.provider or None,
            model=req.model or None,
        )
        result = agent.ask(req.question)
        return result.model_dump(mode="json")

    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_spa() -> FileResponse:
            return FileResponse(index_file)

    return app


app = create_app()


def main() -> None:
    """Launch the LeaseLens web app and API via uvicorn."""
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("lease_lens.api:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
