"""Unit tests for Milestone 2: Markdown tables, scanned PDFs, LLM extraction, and retries."""

import base64
from pathlib import Path

from lease_lens.extractor import extract_lease
from lease_lens.llm_client import LLMResponse
from lease_lens.pdf_loader import (
    load_pdf,
    render_page_as_jpeg_base64,
    render_page_as_png_base64,
)

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_leases"


def test_table_extracted_as_markdown() -> None:
    doc = load_pdf(SAMPLE_DIR / "01_standard_office_lease.pdf")
    assert "|" in doc.full_markdown
    assert "$43,775.00" in doc.full_markdown
    assert doc.needs_ocr_pages == []


def test_scanned_pdf_triggers_needs_ocr_and_png_render() -> None:
    pdf_path = SAMPLE_DIR / "04_scanned_medical_clinic_lease.pdf"
    doc = load_pdf(pdf_path)
    assert doc.page_count == 2
    assert doc.needs_ocr_pages == [1, 2]

    b64 = render_page_as_png_base64(pdf_path, page_number=1)
    raw = base64.b64decode(b64)
    assert raw.startswith(b"\x89PNG")

    jpg_b64 = render_page_as_jpeg_base64(pdf_path, page_number=1)
    jpg_raw = base64.b64decode(jpg_b64)
    assert jpg_raw.startswith(b"\xff\xd8\xff")
    assert len(jpg_raw) < len(raw)

def test_extract_lease_mock_all_samples() -> None:
    cases = [
        ("01_standard_office_lease.pdf", "markdown", "Apex Tech Solutions LLC", 510000.0, 510000.0),
        ("02_retail_lease_uncapped_cam.pdf", "markdown", "BrewCraft Roasters Inc.", 172800.0, 172800.0),
        ("03_warehouse_lease_math_anomaly.pdf", "markdown", "SwiftLogix Distribution Corp.", 330000.0, 310000.0),
        ("04_scanned_medical_clinic_lease.pdf", "vision", "ClearView Diagnostics Clinic PC", 288000.0, 288000.0),
    ]
    for file_name, expected_mode, expected_tenant, computed_annual, stated_annual in cases:
        res = extract_lease(SAMPLE_DIR / file_name, provider="mock")
        assert res.metrics.input_mode == expected_mode
        assert res.metrics.estimated_cost_usd == 0.0
        assert res.extraction.tenant_name == expected_tenant
        assert res.extraction.annual_base_rent_usd == computed_annual
        assert res.extraction.stated_annual_rent_usd == stated_annual
        assert len(res.extraction.citations) >= 3


def test_validation_retry_guardrail(monkeypatch) -> None:
    calls = {"count": 0}
    valid_json = """{
      "tenant_name": "Retry Corp",
      "landlord_name": "Test Landlord LLC",
      "property_address": "100 Main St",
      "leased_area_sqft": 1200,
      "commencement_date": "2026-01-01",
      "expiration_date": "2027-01-01",
      "base_monthly_rent_usd": 5000,
      "citations": []
    }"""

    def fake_call_llm_json(**kwargs) -> LLMResponse:
        calls["count"] += 1
        content = '{"tenant_name": "Broken"' if calls["count"] == 1 else valid_json
        return LLMResponse(
            content=content,
            provider="mock",
            model="mock-retry",
            input_tokens=100,
            output_tokens=50,
            latency_ms=10,
            estimated_cost_usd=0.0,
        )

    monkeypatch.setattr("lease_lens.extractor.call_llm_json", fake_call_llm_json)
    result = extract_lease(SAMPLE_DIR / "01_standard_office_lease.pdf", provider="mock", max_retries=1)
    assert calls["count"] == 2
    assert result.metrics.retries == 1
    assert result.extraction.tenant_name == "Retry Corp"
    assert result.metrics.input_tokens == 200
