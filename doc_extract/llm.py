"""Optional LLM refinement for layouts the deterministic parser cannot read.

Disabled by default. Enable with `--llm` and an API key in the environment:

    OPENAI_API_KEY=...            (required)
    OPENAI_BASE_URL=...           (optional; any OpenAI-compatible endpoint)
    DOC_EXTRACT_MODEL=gpt-4o-mini (optional)

The deterministic extractor is the source of truth. The LLM only fills fields
that are still missing, and every value it supplies is tagged with a lower
confidence so a human still reviews it.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request

from .models import Field, Invoice, LineItem
from .normalize import parse_date, parse_money

LOG = logging.getLogger("doc_extract.llm")

_PROMPT = """Extract invoice fields from the text below. Reply with JSON only:
{
  "vendor": string|null,
  "invoice_number": string|null,
  "invoice_date": "YYYY-MM-DD"|null,
  "due_date": "YYYY-MM-DD"|null,
  "currency": "USD"|"EUR"|"GBP"|"AED"|... |null,
  "subtotal": number|null,
  "tax": number|null,
  "total": number|null,
  "line_items": [{"description": string, "quantity": number|null,
                  "unit_price": number|null, "amount": number|null}]
}
Do not invent values. Use null when a field is not present.

TEXT:
"""


def available() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def refine(invoice: Invoice, *, timeout: float = 45.0) -> Invoice:
    """Fill missing fields with an OpenAI-compatible chat completion."""
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        LOG.warning("--llm requested but OPENAI_API_KEY is not set; using deterministic output")
        return invoice

    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("DOC_EXTRACT_MODEL", "gpt-4o-mini")
    body = json.dumps(
        {
            "model": model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "You are a precise invoice parser. Return JSON only."},
                {"role": "user", "content": _PROMPT + invoice.raw_text[:12000]},
            ],
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        f"{base}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read())
        content = payload["choices"][0]["message"]["content"]
        data = json.loads(content)
    except Exception as exc:  # noqa: BLE001 - optional path must never break the run
        LOG.warning("LLM refinement failed, keeping deterministic output: %s", exc)
        return invoice

    _fill_missing(invoice, data)
    return invoice


def _fill_missing(invoice: Invoice, data: dict) -> None:
    simple = {
        "vendor": invoice.vendor,
        "invoice_number": invoice.invoice_number,
        "currency": invoice.currency,
    }
    for key, field in simple.items():
        value = data.get(key)
        if field.value is None and value:
            field.value = str(value)
            field.confidence = 0.7
            field.evidence = "LLM fallback"

    for key, field, parser in (
        ("invoice_date", invoice.invoice_date, parse_date),
        ("due_date", invoice.due_date, parse_date),
        ("subtotal", invoice.subtotal, parse_money),
        ("tax", invoice.tax, parse_money),
        ("total", invoice.total, parse_money),
    ):
        value = data.get(key)
        if field.value is None and value is not None:
            parsed = parser(value)
            if parsed is not None:
                field.value = parsed
                field.confidence = 0.7
                field.evidence = "LLM fallback"

    if not invoice.line_items and isinstance(data.get("line_items"), list):
        items = []
        for row in data["line_items"][:200]:
            if not isinstance(row, dict) or not row.get("description"):
                continue
            items.append(
                LineItem(
                    description=str(row["description"])[:300],
                    quantity=parse_money(row.get("quantity")),
                    unit_price=parse_money(row.get("unit_price")),
                    amount=parse_money(row.get("amount")),
                )
            )
        invoice.line_items = items
