"""Field extraction: label-first, position-second, with a confidence for each.

The order matters. A labelled value ("Invoice No: X") is far more trustworthy
than a positional guess ("the first line is probably the vendor"), and the
confidence score records that difference so a human can review only the fields
that need it.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from .models import Field, Invoice, LineItem
from .normalize import clean_text, detect_currency, parse_date, parse_money

_MONEY = re.compile(r"[-+]?\d[\d,]*(?:\.\d{1,2})?")
_DATE = re.compile(
    r"(?i)(\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})"
)
_INVOICE_NO = re.compile(
    r"(?i)\b(?:invoice|inv|bill)\s*(?:no\.?|number|num|#)?\s*[:#\-]?\s*"
    r"([A-Z0-9][A-Z0-9._/\-]{2,})"
)
_COMPANY_HINT = re.compile(
    r"(?i)\b(co\.?|llc|ltd\.?|inc\.?|corp\.?|gmbh|fz-?llc|company|services|"
    r"supply|logistics|solutions|trading|industries|group)\b"
)

_VENDOR_LABELS = ("bill from", "vendor", "seller", "supplier", "from")

_ROW = re.compile(
    r"^(?P<desc>.+?)\s{2,}(?P<qty>\d+(?:\.\d+)?)\s+"
    r"(?P<unit>[$€£₹]?\s?[\d,]+(?:\.\d{1,2})?)\s+"
    r"(?P<amount>[$€£₹]?\s?[\d,]+(?:\.\d{1,2})?)\s*$"
)
_ROW_TWO_COL = re.compile(
    r"^(?P<desc>.+?)\s{2,}(?P<amount>[$€£₹]?\s?[\d,]+\.\d{2})\s*$"
)
_ROW_MULTIPLY = re.compile(
    r"(?i)^(?P<qty>\d+(?:\.\d+)?)\s*x\s*(?P<desc>.+?)\s*@\s*"
    r"(?P<unit>[\d,]+(?:\.\d+)?)\s*=?\s*(?P<amount>[\d,]+(?:\.\d+)?)$"
)
_TERMINATORS = (
    "subtotal", "sub total", "sub-total", "total", "tax", "vat", "gst",
    "amount due", "balance due", "payment terms", "net 30", "net 15",
)


def extract_invoice(text: str, source: str = "") -> Invoice:
    """Extract an Invoice from plain text."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    invoice = Invoice(source=source, raw_text=text)

    invoice.vendor = _find_vendor(lines)
    invoice.invoice_number = _find_invoice_number(lines)
    invoice.currency = _find_currency(text)
    invoice.invoice_date, invoice.due_date = _find_dates(lines)
    invoice.subtotal = _find_amount(
        lines, ("subtotal", "sub total", "sub-total", "net amount", "net total")
    )
    invoice.tax = _find_amount(
        lines,
        ("sales tax", "vat", "gst", "tax"),
        exclude=("tax invoice", "tax id", "tax no", "vat no", "vat number", "trn", "registration"),
    )
    invoice.total = _find_amount(
        lines,
        ("amount due", "total due", "grand total", "balance due", "total"),
        exclude=("subtotal", "sub total", "sub-total"),
    )
    invoice.line_items = _find_line_items(lines)

    _reconcile(invoice)
    return invoice


def _find_vendor(lines: list[str]) -> Field:
    for line in lines[:10]:
        low = line.lower()
        for label in _VENDOR_LABELS:
            if low.startswith(label):
                value = re.sub(
                    r"(?i)^" + re.escape(label) + r"\s*[:#\-]?\s*", "", line
                ).strip()
                if value and re.search(r"[A-Za-z]{2}", value):
                    return Field(value, 0.95, line)

    for line in lines[:5]:
        if not re.search(r"[A-Za-z]{3}", line):
            continue
        if re.search(r"(?i)\b(invoice|receipt|statement|tax invoice|quotation)\b", line):
            continue
        confidence = 0.8 if _COMPANY_HINT.search(line) else 0.6
        return Field(line, confidence, line)
    return Field(None, 0.0)


def _find_invoice_number(lines: list[str]) -> Field:
    for line in lines[:20]:
        match = _INVOICE_NO.search(line)
        if not match:
            continue
        value = match.group(1).strip(" .:-#")
        if not re.search(r"\d", value):
            continue
        if value.upper() in {"INVOICE", "BILL", "TAX"}:
            continue
        return Field(value, 0.9, line)
    return Field(None, 0.0)


def _find_currency(text: str) -> Field:
    code, confidence = detect_currency(text)
    if code:
        return Field(code, confidence, f"detected {code}")
    return Field(None, 0.0)


def _find_dates(lines: list[str]) -> tuple[Field, Field]:
    invoice_date = Field(None, 0.0)
    due_date = Field(None, 0.0)

    for line in lines[:25]:
        match = _DATE.search(line)
        if not match:
            continue
        iso = parse_date(match.group(1))
        if not iso:
            continue
        low = line.lower()
        if "due" in low and due_date.value is None:
            due_date = Field(iso, 0.92, line)
        elif ("date" in low or "issued" in low) and invoice_date.value is None:
            invoice_date = Field(iso, 0.9, line)

    if invoice_date.value is None:
        for line in lines[:25]:
            match = _DATE.search(line)
            if match:
                iso = parse_date(match.group(1))
                if iso:
                    invoice_date = Field(iso, 0.6, line)
                    break

    # "Net 30" is a real, checkable due-date rule when no due date is printed.
    if due_date.value is None and invoice_date.value is not None:
        for line in lines:
            terms = re.search(r"(?i)\bnet\s*(\d{1,2})\b", line)
            if terms:
                try:
                    base = date.fromisoformat(invoice_date.value)
                except ValueError:
                    break
                derived = (base + timedelta(days=int(terms.group(1)))).isoformat()
                due_date = Field(derived, 0.7, f"derived from '{line.strip()}'")
                break

    return invoice_date, due_date


def _find_amount(
    lines: list[str],
    labels: tuple[str, ...],
    *,
    exclude: tuple[str, ...] = (),
    confidence: float = 0.95,
) -> Field:
    for line in lines:
        low = line.lower()
        if any(marker in low for marker in exclude):
            continue
        for label in labels:
            position = low.find(label)
            if position == -1:
                continue
            tail = line[position + len(label):]
            tokens = _MONEY.findall(tail)
            if not tokens:
                continue
            value = parse_money(tokens[-1])
            if value is not None:
                return Field(value, confidence, line.strip())
    return Field(None, 0.0)


def _find_line_items(lines: list[str]) -> list[LineItem]:
    start = None
    for index, line in enumerate(lines):
        low = line.lower()
        has_name = "description" in low or "item" in low
        has_qty = "qty" in low or "quantity" in low
        if has_name and has_qty:
            start = index + 1
            break

    # Plenty of real invoices omit the column header entirely. In that case,
    # start at the first line that actually looks like an item row instead of
    # giving up.
    if start is None:
        for index, line in enumerate(lines):
            if _ROW.match(line) or _ROW_MULTIPLY.match(line):
                start = index
                break

    items: list[LineItem] = []
    for line in lines[start:] if start is not None else []:
        low = line.lower()
        if any(marker in low for marker in _TERMINATORS):
            break

        match = _ROW.match(line)
        if match:
            items.append(
                LineItem(
                    description=clean_text(match.group("desc")),
                    quantity=parse_money(match.group("qty")),
                    unit_price=parse_money(match.group("unit")),
                    amount=parse_money(match.group("amount")),
                )
            )
            continue

        match = _ROW_MULTIPLY.match(line)
        if match:
            items.append(
                LineItem(
                    description=clean_text(match.group("desc")),
                    quantity=parse_money(match.group("qty")),
                    unit_price=parse_money(match.group("unit")),
                    amount=parse_money(match.group("amount")),
                )
            )
            continue

        match = _ROW_TWO_COL.match(line)
        if match and not re.search(r"(?i)(http|www\.|@)", line):
            items.append(
                LineItem(
                    description=clean_text(match.group("desc")),
                    quantity=None,
                    unit_price=None,
                    amount=parse_money(match.group("amount")),
                )
            )

    return items


def _reconcile(invoice: Invoice) -> None:
    """Cross-check the numbers and adjust confidence based on what agrees."""
    subtotal = invoice.subtotal.value
    tax = invoice.tax.value
    total = invoice.total.value

    if total is None and subtotal is not None:
        derived = subtotal + (tax or 0.0)
        invoice.total = Field(derived, 0.75, "derived from subtotal + tax")
        invoice.warnings.append("Total derived from subtotal + tax")
        total = derived

    if tax is None and total is not None and subtotal is not None:
        derived = round(total - subtotal, 2)
        if derived >= 0:
            invoice.tax = Field(derived, 0.7, "derived from total - subtotal")
            tax = derived

    if total is not None and subtotal is not None:
        expected = subtotal + (tax or 0.0)
        tolerance = max(0.02, abs(total) * 0.01)
        if abs(expected - total) <= tolerance:
            invoice.total.confidence = min(1.0, invoice.total.confidence + 0.03)
            if invoice.subtotal.value is not None:
                invoice.subtotal.confidence = min(1.0, invoice.subtotal.confidence + 0.02)
        else:
            invoice.warnings.append(
                f"Total {total:,.2f} does not match subtotal + tax ({expected:,.2f})"
            )
            invoice.total.confidence = max(0.3, invoice.total.confidence - 0.3)

    if invoice.line_items and subtotal is not None:
        summed = sum(item.amount for item in invoice.line_items if item.amount is not None)
        tolerance = max(0.02, abs(subtotal) * 0.01)
        if abs(summed - subtotal) <= tolerance:
            invoice.subtotal.confidence = min(1.0, invoice.subtotal.confidence + 0.02)
        else:
            invoice.warnings.append(
                f"Line items sum to {summed:,.2f}, subtotal is {subtotal:,.2f}"
            )
    elif not invoice.line_items:
        invoice.warnings.append("No line items detected")
