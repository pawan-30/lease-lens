"""Structured CRE lease extraction with automatic Markdown/Vision routing and retries."""

import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from lease_lens.llm_client import call_llm_json
from lease_lens.pdf_loader import estimate_tokens, load_pdf, render_page_as_jpeg_base64
from lease_lens.schemas import ExtractionMetrics, ExtractionResult, LeaseExtraction

# Safety cap for prompt size so huge multi-page PDFs stay well inside model context windows.
MAX_MARKDOWN_TOKENS = 60_000

SYSTEM_PROMPT = f"""You are a precise Commercial Real Estate (CRE) lease analyst.
Extract structured lease terms from the provided lease document and return ONLY valid JSON matching this JSON Schema:

{json.dumps(LeaseExtraction.model_json_schema(), indent=2)}

Rules:
1. Return ONLY raw JSON (no markdown fences, no commentary). Do not include computed fields like annual_base_rent_usd.
2. NEVER invent, guess, or fabricate values for blank templates or unfilled placeholders such as [Lessee Name], [Lessor Name], [Lease Amount per Month], _____, or "Click or tap here to enter text".
3. If a document is an unfilled template or form with placeholders, set `is_blank_template` to true and set every unfilled field (tenant_name, landlord_name, property_address, leased_area_sqft, commencement_date, expiration_date, base_monthly_rent_usd, etc.) to null.
4. Detect `currency` as a 3-letter code when clear (e.g. "USD" for $, "INR" for Rs. / INR / ₹).
5. Dates must be YYYY-MM-DD format when explicitly filled in, otherwise null.
6. Extract stated_annual_rent_usd EXACTLY as written in the document if present (never "fix" arithmetic errors in the PDF—our audit layer checks math separately).
7. Populate `citations` with 1-based `page_number` and a short verbatim `quote` for key fields (or key placeholders if blank).
"""


def _strip_json_fences(raw: str) -> str:
    """Remove optional ```json ... ``` wrappers returned by some LLMs."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _apply_token_budget(markdown_text: str) -> str:
    """Truncate oversized documents gracefully to stay within MAX_MARKDOWN_TOKENS."""
    if estimate_tokens(markdown_text) <= MAX_MARKDOWN_TOKENS:
        return markdown_text
    max_chars = MAX_MARKDOWN_TOKENS * 4
    return (
        markdown_text[:max_chars]
        + "\n\n[TRUNCATED: Document exceeded 60,000-token context budget.]"
    )


def extract_lease(
    pdf_path: str | Path,
    provider: str | None = None,
    model: str | None = None,
    max_retries: int = 1,
) -> ExtractionResult:
    """Load a PDF, route to Markdown/Vision/Hybrid mode, and validate output via Pydantic."""
    doc = load_pdf(pdf_path)
    ocr_pages = doc.needs_ocr_pages

    images: list[str] | None = None
    input_mode: Literal["markdown", "vision", "hybrid"]

    if not ocr_pages:
        input_mode = "markdown"
        bounded_md = _apply_token_budget(doc.full_markdown)
        base_prompt = (
            f"Extract the lease terms from '{doc.file_name}' below.\n\n"
            f"{bounded_md}"
        )
    elif len(ocr_pages) == doc.page_count:
        input_mode = "vision"
        images = [
            render_page_as_jpeg_base64(pdf_path, page_num)
            for page_num in range(1, doc.page_count + 1)
        ]
        base_prompt = (
            f"'{doc.file_name}' is a scanned {doc.page_count}-page PDF. "
            f"Read the attached page images in exact order (Page 1 to Page {doc.page_count}) "
            "and extract all lease terms with accurate 1-based page citations."
        )
    else:
        input_mode = "hybrid"
        images = [
            render_page_as_jpeg_base64(pdf_path, page_num) for page_num in ocr_pages
        ]
        bounded_md = _apply_token_budget(doc.full_markdown)
        base_prompt = (
            f"Extract the lease terms from '{doc.file_name}'. Text pages are below; "
            f"scanned pages {ocr_pages} are attached as PNG images in that order.\n\n"
            f"{bounded_md}"
        )

    total_in = 0
    total_out = 0
    total_latency = 0
    total_cost = 0.0
    last_error = ""
    used_provider = provider or "mock"
    used_model = model or "unknown"

    for attempt in range(max_retries + 1):
        prompt = base_prompt
        if attempt > 0:
            prompt = (
                f"{base_prompt}\n\n"
                f"Your previous JSON output failed validation with this error:\n{last_error}\n"
                "Fix the JSON and return ONLY valid JSON matching the schema."
            )

        resp = call_llm_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=prompt,
            image_b64_list=images,
            provider=provider,
            model=model,
            file_name=doc.file_name,
        )
        used_provider = resp.provider
        used_model = resp.model
        total_in += resp.input_tokens
        total_out += resp.output_tokens
        total_latency += resp.latency_ms
        total_cost = round(total_cost + resp.estimated_cost_usd, 6)

        try:
            extraction = LeaseExtraction.model_validate_json(
                _strip_json_fences(resp.content)
            )
            return ExtractionResult(
                file_name=doc.file_name,
                extraction=extraction,
                metrics=ExtractionMetrics(
                    provider=used_provider,
                    model=used_model,
                    input_mode=input_mode,
                    input_tokens=total_in,
                    output_tokens=total_out,
                    latency_ms=total_latency,
                    estimated_cost_usd=total_cost,
                    retries=attempt,
                ),
            )
        except (ValidationError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            if attempt >= max_retries:
                raise ValueError(
                    f"Extraction failed schema validation after {attempt + 1} attempt(s): {last_error}"
                ) from exc

    raise RuntimeError("Unreachable extraction loop exit")


def _main() -> None:
    parser = argparse.ArgumentParser(description="Extract structured terms from a lease PDF.")
    parser.add_argument("pdf_path", help="Path to the PDF lease file")
    parser.add_argument("--provider", default=None, help="mock | gemini | groq | openai | anthropic")
    parser.add_argument("--model", default=None, help="Optional model override")
    args = parser.parse_args()

    result = extract_lease(args.pdf_path, provider=args.provider, model=args.model)
    ext = result.extraction
    m = result.metrics

    area = f"{ext.leased_area_sqft:,.0f} sqft" if ext.leased_area_sqft is not None else "N/A"
    term = (
        f"{ext.commencement_date} -> {ext.expiration_date}"
        if ext.commencement_date or ext.expiration_date
        else "N/A"
    )
    monthly = (
        f"{ext.base_monthly_rent_usd:,.2f}"
        if ext.base_monthly_rent_usd is not None
        else "N/A"
    )
    annual = (
        f"{ext.annual_base_rent_usd:,.2f}"
        if ext.annual_base_rent_usd is not None
        else "N/A"
    )

    print(f"=== {result.file_name} ===")
    print(f"Blank Template:{ext.is_blank_template} | Currency: {ext.currency or 'N/A'}")
    print(f"Tenant:        {ext.tenant_name or 'N/A'}")
    print(f"Landlord:      {ext.landlord_name or 'N/A'}")
    print(f"Property:      {ext.property_address or 'N/A'} ({area})")
    print(f"Term:          {term}")
    print(f"Monthly Rent:  {monthly} (Computed Annual: {annual})")
    if ext.stated_annual_rent_usd is not None:
        print(f"Stated Annual: {ext.stated_annual_rent_usd:,.2f}")
    print(f"Escalation:    {ext.annual_escalation_pct}% | CAM Cap: {ext.cam_cap_pct}")
    print(f"Citations:     {len(ext.citations)}")
    print(
        f"Metrics:       provider={m.provider}, model={m.model}, mode={m.input_mode}, "
        f"tokens={m.input_tokens}/{m.output_tokens}, latency={m.latency_ms}ms, "
        f"cost=${m.estimated_cost_usd:.6f}, retries={m.retries}"
    )
    print("\n--- Validated JSON ---")
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    _main()
