"""Integration tests for Milestone 6: FastAPI endpoints, upload guardrails, SPA, and CI/Docker files."""

from pathlib import Path

from fastapi.testclient import TestClient

from lease_lens.api import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = REPO_ROOT / "data" / "sample_leases"


def test_api_health_samples_benchmarks_and_spa(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=tmp_path / "api_test.db"))

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    samples = client.get("/api/samples")
    assert samples.status_code == 200
    assert len(samples.json()) >= 4

    bench = client.get("/api/benchmarks")
    assert bench.status_code == 200
    assert bench.json()["available"] is True
    assert len(bench.json()["models"]) >= 2

    spa = client.get("/")
    assert spa.status_code == 200
    assert "LeaseLens" in spa.text


def test_api_analyze_sample_security_and_upload(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=tmp_path / "api_upload.db"))

    # Path traversal guard must block reads outside data/
    bad_path = client.post(
        "/api/analyze/sample",
        json={"sample_path": "../.env", "provider": "mock"},
    )
    assert bad_path.status_code == 400

    # Sample analysis
    res_sample = client.post(
        "/api/analyze/sample",
        json={
            "sample_path": "data/sample_leases/02_retail_lease_uncapped_cam.pdf",
            "provider": "mock",
        },
    )
    assert res_sample.status_code == 200
    assert res_sample.json()["audit"]["needs_human_review"] is True

    # Non-PDF upload rejected
    bad_upload = client.post(
        "/api/analyze/upload",
        data={"provider": "mock"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_upload.status_code == 400

    # Real PDF upload preserves filename and runs deterministic audit
    pdf_bytes = (SAMPLE_DIR / "03_warehouse_lease_math_anomaly.pdf").read_bytes()
    res_upload = client.post(
        "/api/analyze/upload",
        data={"provider": "mock"},
        files={"file": ("03_warehouse_lease_math_anomaly.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_upload.status_code == 200
    data = res_upload.json()
    assert data["file_name"] == "03_warehouse_lease_math_anomaly.pdf"
    codes = {f["code"] for f in data["audit"]["flags"]}
    assert "RENT_MATH_MISMATCH" in codes

    leases = client.get("/api/leases")
    assert leases.status_code == 200
    assert leases.json()["count"] == 2


def test_api_ask_portfolio_agent(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=tmp_path / "api_ask.db"))
    for path in (
        "data/sample_leases/01_standard_office_lease.pdf",
        "data/sample_leases/02_retail_lease_uncapped_cam.pdf",
    ):
        r = client.post("/api/analyze/sample", json={"sample_path": path, "provider": "mock"})
        assert r.status_code == 200

    ask = client.post(
        "/api/ask",
        json={"question": "Which leases need human review?", "provider": "mock"},
    )
    assert ask.status_code == 200
    payload = ask.json()
    assert len(payload["steps"]) >= 2
    assert "02_retail_lease_uncapped_cam.pdf" in payload["answer"]


def test_devops_and_ci_files_valid() -> None:
    dockerfile = REPO_ROOT / "Dockerfile"
    dockerignore = REPO_ROOT / ".dockerignore"
    ci_yml = REPO_ROOT / ".github" / "workflows" / "ci.yml"

    assert dockerfile.exists() and "uvicorn lease_lens.api:app" in dockerfile.read_text(encoding="utf-8")
    assert dockerignore.exists() and ".env" in dockerignore.read_text(encoding="utf-8")
    ci_text = ci_yml.read_text(encoding="utf-8")
    assert "pytest" in ci_text
    assert "pip-audit" in ci_text
    assert "trivy" in ci_text.lower()

    bicep = REPO_ROOT / "infra" / "main.bicep"
    azure_yml = REPO_ROOT / ".github" / "workflows" / "deploy-azure.yml"
    assert bicep.exists() and "Microsoft.App/containerApps" in bicep.read_text(encoding="utf-8")
    assert azure_yml.exists() and "infra/main.bicep" in azure_yml.read_text(encoding="utf-8")
