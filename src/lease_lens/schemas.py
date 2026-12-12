"""Pydantic v2 data contracts for PDF loading, extraction, audits, and agent traces."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field, model_validator


class PageText(BaseModel):
    """Extracted text, markdown, and metadata for a single PDF page."""

    page_number: int = Field(ge=1, description="1-based page index in the PDF")
    text: str
    markdown: str = ""
    char_count: int = Field(ge=0)
    needs_ocr: bool = Field(
        description="True when extracted text is too sparse and likely scanned"
    )


class LoadedDocument(BaseModel):
    """Complete text representation of a loaded PDF document."""

    file_name: str
    file_path: str
    page_count: int = Field(ge=0)
    pages: list[PageText]

    @property
    def full_text(self) -> str:
        """Join plain page text with explicit page markers."""
        sections = [
            f"--- PAGE {page.page_number} ---\n{page.text}" for page in self.pages
        ]
        return "\n\n".join(sections)

    @property
    def full_markdown(self) -> str:
        """Join page markdown (falling back to plain text) with page markers."""
        sections = [
            f"--- PAGE {page.page_number} ---\n{page.markdown or page.text}"
            for page in self.pages
        ]
        return "\n\n".join(sections)

    @property
    def needs_ocr_pages(self) -> list[int]:
        """Return 1-based page numbers that appear scanned and need vision/OCR."""
        return [page.page_number for page in self.pages if page.needs_ocr]


class Citation(BaseModel):
    """Links an extracted field back to an exact quote and page in the source PDF."""

    field_name: str
    page_number: int = Field(ge=1)
    quote: str


class RiskFlag(BaseModel):
    """Audit warning or business risk detected in a lease."""

    severity: Literal["low", "medium", "high"]
    code: str
    message: str
    page_number: int | None = Field(default=None, ge=1)


class LeaseExtraction(BaseModel):
    """Structured commercial real estate lease terms with nullable fields for incomplete/template PDFs."""

    tenant_name: str | None = Field(default=None, min_length=1)
    landlord_name: str | None = Field(default=None, min_length=1)
    property_address: str | None = Field(default=None, min_length=1)
    leased_area_sqft: float | None = Field(default=None, gt=0)
    commencement_date: date | None = None
    expiration_date: date | None = None
    base_monthly_rent_usd: float | None = Field(default=None, gt=0)
    stated_annual_rent_usd: float | None = Field(
        default=None,
        ge=0,
        description="Annual rent explicitly stated in the PDF text, if any",
    )
    currency: str | None = Field(
        default=None,
        description="3-letter currency code such as USD or INR",
    )
    is_blank_template: bool = Field(
        default=False,
        description="True if document is an unfilled template with blanks or placeholders",
    )
    security_deposit_usd: float | None = Field(default=None, ge=0)
    annual_escalation_pct: float | None = Field(default=None, ge=0, le=100)
    cam_cap_pct: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Annual CAM increase cap percentage; None if uncapped or unspecified",
    )
    renewal_option_summary: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    risk_flags: list[RiskFlag] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_dates(self) -> "LeaseExtraction":
        """Ensure expiration date comes strictly after commencement when both exist."""
        if (
            self.commencement_date is not None
            and self.expiration_date is not None
            and self.expiration_date <= self.commencement_date
        ):
            raise ValueError(
                "expiration_date must be after commencement_date "
                f"({self.commencement_date} -> {self.expiration_date})"
            )
        return self

    @computed_field
    @property
    def annual_base_rent_usd(self) -> float | None:
        """Compute exact annual base rent from monthly rent when available."""
        if self.base_monthly_rent_usd is None:
            return None
        return round(self.base_monthly_rent_usd * 12, 2)


class ExtractionMetrics(BaseModel):
    """Telemetry recorded for a single PDF extraction run."""

    provider: str
    model: str
    input_mode: Literal["markdown", "vision", "hybrid"]
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    retries: int = Field(default=0, ge=0)


class ExtractionResult(BaseModel):
    """Combined output of structured lease extraction and its run metrics."""

    file_name: str
    extraction: LeaseExtraction
    metrics: ExtractionMetrics


class AuditReport(BaseModel):
    """Deterministic Python audit verdict on an extracted lease."""

    needs_human_review: bool
    risk_score: int = Field(ge=0, le=100)
    flags: list[RiskFlag] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    summary: str


class AnalysisRecord(BaseModel):
    """Persisted end-to-end analysis record stored in SQLite."""

    run_id: str
    timestamp_utc: str
    file_name: str
    file_path: str
    extraction: LeaseExtraction
    metrics: ExtractionMetrics
    audit: AuditReport


class AgentStep(BaseModel):
    """Single step in a tool-calling agent execution trace."""

    step_number: int = Field(ge=1)
    action: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    observation_preview: str = ""
    latency_ms: int = Field(default=0, ge=0)


class AgentRunResult(BaseModel):
    """Complete result and trace of a portfolio agent question."""

    trace_id: str
    timestamp_utc: str
    question: str
    answer: str
    steps: list[AgentStep] = Field(default_factory=list)
    provider: str
    model: str
    total_tokens: int = Field(default=0, ge=0)
    total_latency_ms: int = Field(default=0, ge=0)
