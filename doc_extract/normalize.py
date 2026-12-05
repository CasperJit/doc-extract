"""Normalization helpers for money, dates, currency and text."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

_MONEY_TOKEN = re.compile(r"[-+]?\d[\d,]*(?:\.\d{1,2})?")
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def clean_text(value: object, max_len: int = 400) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:max_len]


def parse_money(value: object) -> Optional[float]:
    """Parse '$1,234.50', 'AED 4500', '1.234,56' (best effort) into a float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)

    text = str(value).strip()
    if not text:
        return None

    # European format: 1.234,56 -> 1234.56
    if re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", text):
        text = text.replace(".", "").replace(",", ".")

    match = _MONEY_TOKEN.search(text.replace(" ", ""))
    if not match:
        return None
    try:
        return round(float(match.group(0).replace(",", "")), 2)
    except ValueError:
        return None


def parse_number(value: object) -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def detect_currency(text: str) -> tuple[Optional[str], float]:
    """Return (ISO code, confidence) from an explicit code or a symbol."""
    upper = text.upper()
    for code in ("AED", "USD", "EUR", "GBP", "SAR", "CAD", "AUD", "INR", "PHP"):
        if re.search(rf"\b{code}\b", upper):
            return code, 0.95
    for symbol, code in (("€", "EUR"), ("£", "GBP"), ("$", "USD"), ("₹", "INR")):
        if symbol in text:
            return code, 0.8
    return None, 0.0


def parse_date(value: object) -> Optional[str]:
    """Normalize the common invoice date formats to ISO (YYYY-MM-DD)."""
    if not value:
        return None
    raw = clean_text(value, 40)
    if not raw:
        return None

    # ISO first
    match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", raw)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"

    # 03/12/2026 or 12-03-26
    match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", raw)
    if match:
        a, b, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if year < 100:
            year += 2000
        if a > 12 and b <= 12:
            day, month = a, b
        elif b > 12 and a <= 12:
            month, day = a, b
        else:
            day, month = a, b  # international default (day first)
        try:
            return datetime(year, month, day).date().isoformat()
        except ValueError:
            return None

    # 3 Dec 2026
    match = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\b", raw)
    if match:
        month = _MONTHS.get(match.group(2).lower())
        if month:
            try:
                return datetime(int(match.group(3)), month, int(match.group(1))).date().isoformat()
            except ValueError:
                return None

    # December 5, 2026
    match = re.search(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})\b", raw)
    if match:
        month = _MONTHS.get(match.group(1).lower())
        if month:
            try:
                return datetime(int(match.group(3)), month, int(match.group(2))).date().isoformat()
            except ValueError:
                return None

    return None
