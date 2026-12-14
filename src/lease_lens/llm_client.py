"""Unified multi-provider LLM client for JSON extraction and tool calling."""

import json
import os
import re
import time
from typing import Any

from anthropic import Anthropic
from dotenv import load_dotenv
from openai import APIConnectionError, InternalServerError, OpenAI, RateLimitError
from pydantic import BaseModel, Field

load_dotenv()

OPENAI_COMPATIBLE_PROVIDERS: dict[str, dict[str, str]] = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key_env": "GEMINI_API_KEY",
        "default_model": "gemini-3.5-flash-lite",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": "llama-3.3-70b-versatile",
    },
    "openai": {
        "base_url": "",
        "api_key_env": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
}

# Approximate list pricing in USD per 1M (input, output) tokens for cost estimation.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.30, 2.50),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
    "mock-lease-v1": (0.0, 0.0),
}


class LLMResponse(BaseModel):
    """Normalized JSON text response and telemetry across LLM providers."""

    content: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    estimated_cost_usd: float


class ToolCallRequest(BaseModel):
    """Normalized tool call emitted by an LLM during an agent turn."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    extra_content: dict[str, Any] | None = None


class LLMToolTurn(BaseModel):
    """Normalized single turn from a tool-calling chat completion."""

    content: str | None = None
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    estimated_cost_usd: float = 0.0


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute approximate USD cost from token counts using reference pricing."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.0, 0.0))
    cost = (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000
    return round(cost, 6)


def _with_transient_retry(fn: Any, max_attempts: int = 3, base_delay: float = 1.5) -> Any:
    """Retry transient provider 429/5xx/connection hiccups with short backoff."""
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except (APIConnectionError, InternalServerError, RateLimitError):
            if attempt >= max_attempts:
                raise
            time.sleep(base_delay * attempt)


def _resolve_provider(provider: str | None) -> str:
    return (provider or os.getenv("LLM_PROVIDER") or "mock").strip().lower()


def _build_openai_client(resolved_provider: str) -> tuple[OpenAI, str]:
    cfg = OPENAI_COMPATIBLE_PROVIDERS[resolved_provider]
    api_key = os.getenv(cfg["api_key_env"], "").strip()
    if not api_key:
        raise RuntimeError(
            f"Missing API key for provider '{resolved_provider}'. "
            f"Set {cfg['api_key_env']} in your .env file."
        )
    client_kwargs: dict[str, Any] = {"api_key": api_key}
    if cfg["base_url"]:
        client_kwargs["base_url"] = cfg["base_url"]
    return OpenAI(**client_kwargs), cfg["default_model"]


_MOCK_FIXTURES: dict[str, dict[str, Any]] = {
    "01_standard_office_lease.pdf": {
        "tenant_name": "Apex Tech Solutions LLC",
        "landlord_name": "Harborview Commercial Properties LP",
        "property_address": "450 Market Street, Suite 1200, San Francisco, CA 94105",
        "leased_area_sqft": 8500.0,
        "commencement_date": "2026-01-01",
        "expiration_date": "2030-12-31",
        "base_monthly_rent_usd": 42500.0,
        "stated_annual_rent_usd": 510000.0,
        "currency": "USD",
        "is_blank_template": False,
        "security_deposit_usd": 85000.0,
        "annual_escalation_pct": 3.0,
        "cam_cap_pct": 5.0,
        "renewal_option_summary": "One 5-year renewal option at Fair Market Rent with 180 days prior written notice.",
        "citations": [
            {"field_name": "tenant_name", "page_number": 1, "quote": 'Apex Tech Solutions LLC ("Tenant")'},
            {"field_name": "base_monthly_rent_usd", "page_number": 2, "quote": "Base Monthly Rent in the amount of $42,500.00 per month ($510,000.00 per annum)"},
            {"field_name": "cam_cap_pct", "page_number": 2, "quote": "subject to an Annual CAM Cap of 5.0% per lease year"},
            {"field_name": "renewal_option_summary", "page_number": 3, "quote": "one (1) option to renew this Lease for an additional term of five (5) years"},
        ],
        "risk_flags": [],
    },
    "02_retail_lease_uncapped_cam.pdf": {
        "tenant_name": "BrewCraft Roasters Inc.",
        "landlord_name": "Meridian Retail Holdings LLC",
        "property_address": "210 Peachtree Ave, Unit B, Atlanta, GA 30303",
        "leased_area_sqft": 3200.0,
        "commencement_date": "2026-03-01",
        "expiration_date": "2029-02-28",
        "base_monthly_rent_usd": 14400.0,
        "stated_annual_rent_usd": 172800.0,
        "currency": "USD",
        "is_blank_template": False,
        "security_deposit_usd": 28800.0,
        "annual_escalation_pct": 4.5,
        "cam_cap_pct": None,
        "renewal_option_summary": "None (grants NO OPTION TO RENEW; holdover at 200% of Base Monthly Rent).",
        "citations": [
            {"field_name": "tenant_name", "page_number": 1, "quote": 'BrewCraft Roasters Inc. ("Tenant")'},
            {"field_name": "base_monthly_rent_usd", "page_number": 1, "quote": "Base Monthly Rent of $14,400.00 per month ($172,800.00 per year)"},
            {"field_name": "cam_cap_pct", "page_number": 2, "quote": "THIS LEASE CONTAINS NO CAP ON CAM OR OPERATING EXPENSE INCREASES (UNCAPPED CAM)"},
            {"field_name": "renewal_option_summary", "page_number": 2, "quote": "grants NO OPTION TO RENEW or extend the Term"},
        ],
        "risk_flags": [
            {"severity": "high", "code": "UNCAPPED_CAM", "message": "Lease explicitly contains no cap on CAM pass-through increases.", "page_number": 2},
            {"severity": "high", "code": "EARLY_TERMINATION", "message": "Landlord can terminate unilaterally on 30 days notice for redevelopment.", "page_number": 3},
        ],
    },
    "03_warehouse_lease_math_anomaly.pdf": {
        "tenant_name": "SwiftLogix Distribution Corp.",
        "landlord_name": "Heartland Industrial Partners LLC",
        "property_address": "7800 Logistics Parkway, Dallas, TX 75241",
        "leased_area_sqft": 25000.0,
        "commencement_date": "2026-06-01",
        "expiration_date": "2031-05-31",
        "base_monthly_rent_usd": 27500.0,
        "stated_annual_rent_usd": 310000.0,
        "currency": "USD",
        "is_blank_template": False,
        "security_deposit_usd": 55000.0,
        "annual_escalation_pct": 3.5,
        "cam_cap_pct": 6.0,
        "renewal_option_summary": "One 3-year renewal option at 105% of then-current Base Rent with 45 days written notice.",
        "citations": [
            {"field_name": "tenant_name", "page_number": 1, "quote": 'SwiftLogix Distribution Corp. ("Tenant")'},
            {"field_name": "base_monthly_rent_usd", "page_number": 1, "quote": "Base Monthly Rent of $27,500.00 per month, stated herein as an annual base rent of $310,000.00 per year"},
            {"field_name": "cam_cap_pct", "page_number": 2, "quote": "Annual CAM Cap of 6.0% per year"},
            {"field_name": "renewal_option_summary", "page_number": 2, "quote": "at least forty-five (45) days prior to the Expiration Date"},
        ],
        "risk_flags": [],
    },
    "04_scanned_medical_clinic_lease.pdf": {
        "tenant_name": "ClearView Diagnostics Clinic PC",
        "landlord_name": "Bayside Medical Plaza LLC",
        "property_address": "920 Harbor Medical Way, Suite 300, Boston, MA 02116",
        "leased_area_sqft": 4800.0,
        "commencement_date": "2026-04-01",
        "expiration_date": "2031-03-31",
        "base_monthly_rent_usd": 24000.0,
        "stated_annual_rent_usd": 288000.0,
        "currency": "USD",
        "is_blank_template": False,
        "security_deposit_usd": 48000.0,
        "annual_escalation_pct": 2.5,
        "cam_cap_pct": 4.0,
        "renewal_option_summary": "Two 3-year renewal options at Fair Market Rent with 120 days prior written notice.",
        "citations": [
            {"field_name": "tenant_name", "page_number": 1, "quote": "TENANT: ClearView Diagnostics Clinic PC"},
            {"field_name": "base_monthly_rent_usd", "page_number": 1, "quote": "BASE MONTHLY RENT: $24,000.00 per month"},
            {"field_name": "cam_cap_pct", "page_number": 2, "quote": "CAM EXPENSE CAP: 4.0% annual cap"},
            {"field_name": "renewal_option_summary", "page_number": 2, "quote": "two (2) options to renew for three (3) years each"},
        ],
        "risk_flags": [],
    },
    "commercial-property-rental-agreement-format.pdf": {
        "tenant_name": None,
        "landlord_name": None,
        "property_address": None,
        "leased_area_sqft": None,
        "commencement_date": None,
        "expiration_date": None,
        "base_monthly_rent_usd": None,
        "stated_annual_rent_usd": None,
        "currency": "INR",
        "is_blank_template": True,
        "security_deposit_usd": None,
        "annual_escalation_pct": None,
        "cam_cap_pct": None,
        "renewal_option_summary": None,
        "citations": [
            {"field_name": "landlord_name", "page_number": 1, "quote": "between [Lessor Name], Son of [Lessor's Father Name]"},
            {"field_name": "tenant_name", "page_number": 1, "quote": "AND [Lessee Name]"},
            {"field_name": "base_monthly_rent_usd", "page_number": 2, "quote": "monthly rent of Rs. [Lease Amount per Month]"},
        ],
        "risk_flags": [],
    },
    "SAMPLE Commercial Lease Agreement (Base Agreeement SM, LRG, CORP HANGAR FY24.pdf": {
        "tenant_name": None,
        "landlord_name": "Board of Regents of the University of Oklahoma",
        "property_address": None,
        "leased_area_sqft": None,
        "commencement_date": None,
        "expiration_date": None,
        "base_monthly_rent_usd": None,
        "stated_annual_rent_usd": None,
        "currency": "USD",
        "is_blank_template": True,
        "security_deposit_usd": None,
        "annual_escalation_pct": None,
        "cam_cap_pct": None,
        "renewal_option_summary": None,
        "citations": [
            {"field_name": "tenant_name", "page_number": 1, "quote": "Tenant Name: Click or tap here to enter text."},
            {"field_name": "landlord_name", "page_number": 1, "quote": "Board of Regents of the University of Oklahoma"},
        ],
        "risk_flags": [],
    },
}


def _mock_response(file_name: str, user_prompt: str, model: str | None) -> LLMResponse:
    """Return deterministic fixture JSON so tests and demos work offline at $0."""
    payload = _MOCK_FIXTURES.get(file_name)
    if payload is None:
        for name, fixture in _MOCK_FIXTURES.items():
            tenant = fixture.get("tenant_name")
            if name in user_prompt or (tenant and tenant in user_prompt):
                payload = fixture
                break
    if payload is None:
        payload = _MOCK_FIXTURES["01_standard_office_lease.pdf"]

    return LLMResponse(
        content=json.dumps(payload),
        provider="mock",
        model=model or "mock-lease-v1",
        input_tokens=max(1, len(user_prompt) // 4),
        output_tokens=220,
        latency_ms=5,
        estimated_cost_usd=0.0,
    )


def _detect_image_mime(b64: str) -> str:
    """Detect whether a base64 image payload is JPEG or PNG."""
    return "image/jpeg" if b64.startswith("/9j/") else "image/png"


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    image_b64_list: list[str] | None = None,
    provider: str | None = None,
    model: str | None = None,
    file_name: str = "",
) -> LLMResponse:
    """Send a text or multimodal prompt and return JSON content with run metrics."""
    resolved_provider = _resolve_provider(provider)

    if resolved_provider == "mock":
        return _mock_response(file_name=file_name, user_prompt=user_prompt, model=model)

    if resolved_provider in OPENAI_COMPATIBLE_PROVIDERS:
        client, default_model = _build_openai_client(resolved_provider)
        resolved_model = model or default_model

        user_content: str | list[dict[str, Any]]
        if image_b64_list:
            parts: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
            for b64 in image_b64_list:
                mime = _detect_image_mime(b64)
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    }
                )
            user_content = parts
        else:
            user_content = user_prompt

        start = time.perf_counter()
        completion = _with_transient_retry(
            lambda: client.chat.completions.create(
                model=resolved_model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
            )
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        usage = completion.usage
        in_tok = usage.prompt_tokens if usage and usage.prompt_tokens else 0
        out_tok = usage.completion_tokens if usage and usage.completion_tokens else 0
        content = completion.choices[0].message.content or "{}"
        return LLMResponse(
            content=content,
            provider=resolved_provider,
            model=resolved_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost_usd(resolved_model, in_tok, out_tok),
        )

    if resolved_provider == "anthropic":
        api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "Missing API key for provider 'anthropic'. Set ANTHROPIC_API_KEY in .env."
            )
        resolved_model = model or "claude-3-5-haiku-latest"
        client = Anthropic(api_key=api_key)

        blocks: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for b64 in image_b64_list or []:
            blocks.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": _detect_image_mime(b64),
                        "data": b64,
                    },
                }
            )

        start = time.perf_counter()
        message = client.messages.create(
            model=resolved_model,
            max_tokens=2048,
            temperature=0,
            system=system_prompt,
            messages=[{"role": "user", "content": blocks}],
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        text_parts = [b.text for b in message.content if getattr(b, "type", "") == "text"]
        in_tok = getattr(message.usage, "input_tokens", 0)
        out_tok = getattr(message.usage, "output_tokens", 0)
        return LLMResponse(
            content="".join(text_parts) or "{}",
            provider=resolved_provider,
            model=resolved_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost_usd(resolved_model, in_tok, out_tok),
        )

    supported = ["mock", *OPENAI_COMPATIBLE_PROVIDERS.keys(), "anthropic"]
    raise ValueError(
        f"Unsupported LLM provider '{resolved_provider}'. Choose from: {', '.join(supported)}"
    )


def _mock_tool_turn(messages: list[dict[str, Any]], model: str | None) -> LLMToolTurn:
    """Deterministic single-turn tool caller for offline agent testing."""
    tool_messages = [m for m in messages if m.get("role") == "tool"]
    user_messages = [m for m in messages if m.get("role") == "user"]
    question = str(user_messages[-1].get("content", "")) if user_messages else ""

    if not tool_messages:
        q_lower = question.lower()
        pdf_match = re.search(r"[\w\-.()]+\.pdf", question, re.IGNORECASE)
        if ("risk" in q_lower or "review" in q_lower) and not pdf_match:
            tc = ToolCallRequest(id="mock_call_1", name="get_high_risk_leases", arguments={})
        elif pdf_match:
            tc = ToolCallRequest(
                id="mock_call_1",
                name="get_lease_details",
                arguments={"file_name": pdf_match.group(0)},
            )
        else:
            tc = ToolCallRequest(id="mock_call_1", name="list_analyzed_leases", arguments={})

        return LLMToolTurn(
            content=None,
            tool_calls=[tc],
            provider="mock",
            model=model or "mock-lease-v1",
            input_tokens=80,
            output_tokens=20,
            latency_ms=4,
            estimated_cost_usd=0.0,
        )

    last_obs = str(tool_messages[-1].get("content", ""))
    try:
        parsed = json.loads(last_obs)
    except json.JSONDecodeError:
        parsed = last_obs

    if isinstance(parsed, list):
        if not parsed:
            answer = "No matching analyzed leases were found in the SQLite trace store."
        else:
            lines = []
            for item in parsed:
                fname = item.get("file_name", "unknown")
                summary = item.get("summary") or f"risk_score={item.get('risk_score', 0)}"
                lines.append(f"- {fname}: {summary}")
            answer = "Based on the stored lease audit records:\n" + "\n".join(lines)
    elif isinstance(parsed, dict):
        answer = f"Lease record summary: {json.dumps(parsed, indent=2)}"
    else:
        answer = str(parsed)

    return LLMToolTurn(
        content=answer,
        tool_calls=[],
        provider="mock",
        model=model or "mock-lease-v1",
        input_tokens=120,
        output_tokens=60,
        latency_ms=4,
        estimated_cost_usd=0.0,
    )


def call_llm_with_tools(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    provider: str | None = None,
    model: str | None = None,
) -> LLMToolTurn:
    """Execute one chat-completion turn with OpenAI-format tool definitions."""
    resolved_provider = _resolve_provider(provider)

    if resolved_provider == "mock":
        return _mock_tool_turn(messages=messages, model=model)

    if resolved_provider in OPENAI_COMPATIBLE_PROVIDERS:
        client, default_model = _build_openai_client(resolved_provider)
        resolved_model = model or default_model

        start = time.perf_counter()
        completion = _with_transient_retry(
            lambda: client.chat.completions.create(
                model=resolved_model,
                temperature=0,
                messages=messages,
                tools=tools,
            )
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        msg = completion.choices[0].message
        tool_calls: list[ToolCallRequest] = []
        for idx, tc in enumerate(getattr(msg, "tool_calls", None) or []):
            raw_args = tc.function.arguments or "{}"
            try:
                args = json.loads(raw_args)
            except json.JSONDecodeError:
                args = {}
            extra_content = getattr(tc, "extra_content", None)
            if extra_content is None and hasattr(tc, "model_dump"):
                extra_content = tc.model_dump().get("extra_content")
            tool_calls.append(
                ToolCallRequest(
                    id=tc.id or f"call_{idx + 1}",
                    name=tc.function.name,
                    arguments=args if isinstance(args, dict) else {},
                    extra_content=extra_content,
                )
            )

        usage = completion.usage
        in_tok = usage.prompt_tokens if usage and usage.prompt_tokens else 0
        out_tok = usage.completion_tokens if usage and usage.completion_tokens else 0
        return LLMToolTurn(
            content=msg.content,
            tool_calls=tool_calls,
            provider=resolved_provider,
            model=resolved_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost_usd(resolved_model, in_tok, out_tok),
        )

    raise ValueError(
        f"Tool calling currently supports mock, gemini, groq, and openai (got '{resolved_provider}')."
    )
