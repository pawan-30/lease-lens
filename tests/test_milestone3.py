"""Unit tests for Milestone 3: anti-hallucination, deterministic audits, SQLite, and agent."""

from pathlib import Path

from lease_lens.agent import LeasePortfolioAgent, analyze_and_store
from lease_lens.auditor import audit_lease
from lease_lens.extractor import extract_lease
from lease_lens.pdf_loader import load_pdf
from lease_lens.schemas import LeaseExtraction
from lease_lens.trace_store import TraceStore

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_leases"
REAL_DIR = Path(__file__).resolve().parent.parent / "data" / "real_leases"


def test_blank_template_no_hallucination_and_audit() -> None:
    pdf_path = REAL_DIR / "commercial-property-rental-agreement-format.pdf"
    doc = load_pdf(pdf_path)
    result = extract_lease(pdf_path, provider="mock")

    assert result.extraction.is_blank_template is True
    assert result.extraction.currency == "INR"
    assert result.extraction.base_monthly_rent_usd is None
    assert result.extraction.annual_base_rent_usd is None

    audit = audit_lease(result.extraction, doc=doc)
    codes = {flag.code for flag in audit.flags}
    assert "BLANK_TEMPLATE" in codes
    assert "MISSING_REQUIRED_FIELDS" in codes
    assert audit.needs_human_review is True
    assert "base_monthly_rent_usd" in audit.missing_fields


def test_deterministic_audit_catches_traps_without_llm_flags() -> None:
    # Warehouse lease: strip LLM flags to prove Python rules catch math + notice traps.
    doc3 = load_pdf(SAMPLE_DIR / "03_warehouse_lease_math_anomaly.pdf")
    ext3 = extract_lease(SAMPLE_DIR / "03_warehouse_lease_math_anomaly.pdf", provider="mock").extraction
    ext3_clean = LeaseExtraction.model_validate({**ext3.model_dump(), "risk_flags": []})
    audit3 = audit_lease(ext3_clean, doc=doc3)
    codes3 = {f.code for f in audit3.flags}
    assert "RENT_MATH_MISMATCH" in codes3
    assert "SHORT_RENEWAL_NOTICE" in codes3
    assert audit3.needs_human_review is True

    # Retail lease: strip LLM flags to prove Python rules catch uncapped CAM, termination, no renewal.
    doc2 = load_pdf(SAMPLE_DIR / "02_retail_lease_uncapped_cam.pdf")
    ext2 = extract_lease(SAMPLE_DIR / "02_retail_lease_uncapped_cam.pdf", provider="mock").extraction
    ext2_clean = LeaseExtraction.model_validate({**ext2.model_dump(), "risk_flags": []})
    audit2 = audit_lease(ext2_clean, doc=doc2)
    codes2 = {f.code for f in audit2.flags}
    assert "UNCAPPED_CAM" in codes2
    assert "LANDLORD_EARLY_TERMINATION" in codes2
    assert "NO_RENEWAL_OPTION" in codes2
    assert audit2.needs_human_review is True


def test_trace_store_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "test_lease_lens.db"
    rec1 = analyze_and_store(
        SAMPLE_DIR / "01_standard_office_lease.pdf",
        provider="mock",
        db_path=db_path,
    )
    rec2 = analyze_and_store(
        SAMPLE_DIR / "03_warehouse_lease_math_anomaly.pdf",
        provider="mock",
        db_path=db_path,
    )

    store = TraceStore(db_path)
    runs = store.list_runs()
    assert len(runs) == 2
    assert store.get_latest_by_file("01_standard_office_lease.pdf").run_id == rec1.run_id

    high_risk = store.get_high_risk_runs()
    assert [r.file_name for r in high_risk] == [rec2.file_name]


def test_agent_tool_calling_loop_mock(tmp_path: Path) -> None:
    db_path = tmp_path / "agent_test.db"
    analyze_and_store(SAMPLE_DIR / "01_standard_office_lease.pdf", provider="mock", db_path=db_path)
    analyze_and_store(SAMPLE_DIR / "02_retail_lease_uncapped_cam.pdf", provider="mock", db_path=db_path)

    agent = LeasePortfolioAgent(db_path=db_path, provider="mock")
    res = agent.ask("Which leases need human review?")

    assert len(res.steps) >= 2
    assert res.steps[0].tool_name == "get_high_risk_leases"
    assert "02_retail_lease_uncapped_cam.pdf" in res.answer

    traces = TraceStore(db_path).list_agent_traces()
    assert len(traces) == 1
    assert traces[0].trace_id == res.trace_id
