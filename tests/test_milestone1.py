"""Unit tests for Milestone 1: PDF loading and Pydantic lease schemas."""

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from lease_lens.pdf_loader import load_pdf
from lease_lens.schemas import LeaseExtraction

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_leases"


def test_load_sample_leases() -> None:
    expected = [
        ("01_standard_office_lease.pdf", 3, "Apex Tech Solutions LLC"),
        ("02_retail_lease_uncapped_cam.pdf", 3, "BrewCraft Roasters Inc."),
        ("03_warehouse_lease_math_anomaly.pdf", 2, "SwiftLogix Distribution Corp."),
    ]
    for file_name, expected_pages, expected_tenant in expected:
        doc = load_pdf(SAMPLE_DIR / file_name)
        assert doc.file_name == file_name
        assert doc.page_count == expected_pages
        assert len(doc.pages) == expected_pages
        assert all(not page.needs_ocr for page in doc.pages)
        assert "--- PAGE 1 ---" in doc.full_text
        assert expected_tenant in doc.full_text


def test_load_pdf_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_pdf(tmp_path / "does_not_exist.pdf")

    not_a_pdf = tmp_path / "notes.txt"
    not_a_pdf.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match=".pdf"):
        load_pdf(not_a_pdf)


def test_lease_extraction_valid_and_computed_rent() -> None:
    lease = LeaseExtraction(
        tenant_name="Apex Tech Solutions LLC",
        landlord_name="Harborview Commercial Properties LP",
        property_address="450 Market Street, Suite 1200, San Francisco, CA 94105",
        leased_area_sqft=8500.0,
        commencement_date=date(2026, 1, 1),
        expiration_date=date(2030, 12, 31),
        base_monthly_rent_usd=42500.0,
        security_deposit_usd=85000.0,
        annual_escalation_pct=3.0,
        cam_cap_pct=5.0,
        renewal_option_summary="One 5-year renewal option with 180 days notice.",
    )
    assert lease.annual_base_rent_usd == 510000.0


def test_lease_extraction_rejects_invalid_dates_and_rent() -> None:
    with pytest.raises(ValidationError, match="expiration_date"):
        LeaseExtraction(
            tenant_name="Acme Corp",
            landlord_name="Test Landlord",
            property_address="100 Main St",
            leased_area_sqft=1000,
            commencement_date=date(2026, 5, 1),
            expiration_date=date(2026, 5, 1),
            base_monthly_rent_usd=5000,
        )

    with pytest.raises(ValidationError):
        LeaseExtraction(
            tenant_name="Acme Corp",
            landlord_name="Test Landlord",
            property_address="100 Main St",
            leased_area_sqft=1000,
            commencement_date=date(2026, 1, 1),
            expiration_date=date(2027, 1, 1),
            base_monthly_rent_usd=-100,
        )
