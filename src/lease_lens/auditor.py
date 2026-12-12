"""Deterministic Python audit guardrails for extracted CRE leases."""

import re

from lease_lens.schemas import AuditReport, LeaseExtraction, LoadedDocument, RiskFlag

REQUIRED_CORE_FIELDS = [
    "tenant_name",
    "landlord_name",
    "property_address",
    "leased_area_sqft",
    "commencement_date",
    "expiration_date",
    "base_monthly_rent_usd",
]

_PLACEHOLDER_PATTERNS = ("[", "]", "___", "click or tap here")
_WORD_NUMBERS = {
    "thirty": 30,
    "forty-five": 45,
    "forty five": 45,
    "sixty": 60,
    "ninety": 90,
}


def _has_placeholder(value: str | None) -> bool:
    if not value:
        return False
    lower = value.lower()
    return any(token in lower for token in _PLACEHOLDER_PATTERNS)


def _find_page(doc: LoadedDocument | None, needle_regex: str) -> int | None:
    if doc is None:
        return None
    pattern = re.compile(needle_regex, re.IGNORECASE)
    for page in doc.pages:
        if pattern.search(page.text):
            return page.page_number
    return None


def _extract_notice_days(text: str) -> int | None:
    digit_match = re.search(r"\(?(\d{1,3})\)?\s*days?", text, re.IGNORECASE)
    if digit_match:
        return int(digit_match.group(1))
    lower = text.lower()
    for word, val in _WORD_NUMBERS.items():
        if re.search(rf"\b{word}\s+days?\b", lower):
            return val
    return None


def audit_lease(
    extraction: LeaseExtraction,
    doc: LoadedDocument | None = None,
) -> AuditReport:
    """Run deterministic business & math rules over a LeaseExtraction."""
    flags_by_code: dict[str, RiskFlag] = {}
    doc_text = doc.full_text if doc is not None else ""
    doc_lower = doc_text.lower()

    # 1. Blank template / placeholder check
    placeholder_hit = any(
        _has_placeholder(getattr(extraction, field))
        for field in ("tenant_name", "landlord_name", "property_address")
    )
    is_blank = extraction.is_blank_template or placeholder_hit
    if is_blank:
        flags_by_code["BLANK_TEMPLATE"] = RiskFlag(
            severity="high",
            code="BLANK_TEMPLATE",
            message="Document appears to be an unfilled lease template with blank or placeholder fields.",
            page_number=1 if doc is not None else None,
        )

    # 2. Missing required core fields
    missing_fields = [
        field for field in REQUIRED_CORE_FIELDS if getattr(extraction, field) is None
    ]
    if missing_fields:
        flags_by_code["MISSING_REQUIRED_FIELDS"] = RiskFlag(
            severity="high",
            code="MISSING_REQUIRED_FIELDS",
            message=f"Missing required core lease fields: {', '.join(missing_fields)}.",
            page_number=1 if doc is not None else None,
        )

    # 3. Deterministic rent math check (monthly * 12 vs stated annual rent)
    if (
        extraction.annual_base_rent_usd is not None
        and extraction.stated_annual_rent_usd is not None
    ):
        diff = abs(extraction.annual_base_rent_usd - extraction.stated_annual_rent_usd)
        if diff > 1.0:
            flags_by_code["RENT_MATH_MISMATCH"] = RiskFlag(
                severity="high",
                code="RENT_MATH_MISMATCH",
                message=(
                    f"Computed annual rent ({extraction.annual_base_rent_usd:,.2f}) does not match "
                    f"stated annual rent ({extraction.stated_annual_rent_usd:,.2f}); "
                    f"difference of {diff:,.2f}."
                ),
                page_number=_find_page(doc, r"annual\s+(?:base\s+)?rent|per\s+annum|per\s+year"),
            )

    # 4. Uncapped CAM exposure (for filled leases)
    if (
        not is_blank
        and extraction.cam_cap_pct is None
        and ("uncapped" in doc_lower or "no cap" in doc_lower or "common area maintenance" in doc_lower or re.search(r"\bcam\b", doc_lower))
    ):
        flags_by_code["UNCAPPED_CAM"] = RiskFlag(
            severity="high",
            code="UNCAPPED_CAM",
            message="No annual CAM cap detected; tenant may be exposed to uncapped operating expense increases.",
            page_number=_find_page(doc, r"common area maintenance|\bcam\b|no cap"),
        )

    # 5. Unilateral landlord early termination right
    if not is_blank and (
        ("terminate" in doc_lower and "without cause" in doc_lower)
        or ("terminate" in doc_lower and "redevelopment" in doc_lower)
        or "unilateral right to terminate" in doc_lower
    ):
        flags_by_code["LANDLORD_EARLY_TERMINATION"] = RiskFlag(
            severity="high",
            code="LANDLORD_EARLY_TERMINATION",
            message="Landlord holds a unilateral early termination right (e.g., for redevelopment or without cause).",
            page_number=_find_page(doc, r"terminate"),
        )

    # 6. No renewal option
    renewal_text = extraction.renewal_option_summary or ""
    if not is_blank and (
        "no option to renew" in renewal_text.lower()
        or "no renewal" in renewal_text.lower()
        or "no option to renew" in doc_lower
    ):
        flags_by_code["NO_RENEWAL_OPTION"] = RiskFlag(
            severity="medium",
            code="NO_RENEWAL_OPTION",
            message="Lease grants no renewal or extension option beyond the initial term.",
            page_number=_find_page(doc, r"no option to renew|no renewal"),
        )

    # 7. Short renewal notice window (< 90 days)
    if not is_blank and renewal_text:
        notice_days = _extract_notice_days(renewal_text)
        if notice_days is not None and notice_days < 90:
            flags_by_code["SHORT_RENEWAL_NOTICE"] = RiskFlag(
                severity="medium",
                code="SHORT_RENEWAL_NOTICE",
                message=f"Renewal notice window is only {notice_days} days (< 90-day standard).",
                page_number=_find_page(doc, r"renew|notice"),
            )

    # 8. Above-market annual rent escalation (>= 4.0%)
    if extraction.annual_escalation_pct is not None and extraction.annual_escalation_pct >= 4.0:
        flags_by_code["HIGH_ESCALATION"] = RiskFlag(
            severity="medium",
            code="HIGH_ESCALATION",
            message=f"Annual rent escalation is {extraction.annual_escalation_pct:.1f}% (>= 4.0%).",
            page_number=_find_page(doc, r"escalat|anniversary"),
        )

    # Merge any extra LLM-reported flags whose code wasn't already covered deterministically.
    code_aliases = {
        "MATH_MISMATCH": "RENT_MATH_MISMATCH",
        "EARLY_TERMINATION": "LANDLORD_EARLY_TERMINATION",
    }
    for llm_flag in extraction.risk_flags:
        canonical_code = code_aliases.get(llm_flag.code, llm_flag.code)
        if canonical_code not in flags_by_code:
            flags_by_code[canonical_code] = llm_flag

    flags = list(flags_by_code.values())
    severity_weights = {"high": 30, "medium": 15, "low": 5}
    risk_score = min(100, sum(severity_weights[f.severity] for f in flags))
    needs_human_review = any(f.severity == "high" for f in flags) or len(missing_fields) > 0

    if not flags:
        summary = "Clean lease extraction with zero deterministic audit risk flags."
    else:
        codes = ", ".join(f.code for f in flags)
        verdict = "Human review required" if needs_human_review else "Advisory warnings only"
        summary = f"{verdict} (risk_score={risk_score}/100): {codes}."

    return AuditReport(
        needs_human_review=needs_human_review,
        risk_score=risk_score,
        flags=flags,
        missing_fields=missing_fields,
        summary=summary,
    )
