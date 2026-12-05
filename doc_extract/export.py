"""Export extracted invoices as JSON and CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable, Sequence

from .models import Invoice

INVOICE_FIELDS = [
    "source",
    "vendor",
    "invoice_number",
    "invoice_date",
    "due_date",
    "currency",
    "subtotal",
    "tax",
    "total",
    "line_items",
    "mean_confidence",
    "reconciled",
    "warnings",
]

LINE_ITEM_FIELDS = [
    "invoice_number",
    "vendor",
    "description",
    "quantity",
    "unit_price",
    "amount",
]


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_json(invoices: Sequence[Invoice], path: Path) -> None:
    _ensure_parent(path)
    payload = [invoice.to_dict() for invoice in invoices]
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def write_invoices_csv(invoices: Sequence[Invoice], path: Path) -> None:
    _ensure_parent(path)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=INVOICE_FIELDS)
        writer.writeheader()
        for invoice in invoices:
            writer.writerow(
                {
                    "source": invoice.source,
                    "vendor": invoice.vendor.value or "",
                    "invoice_number": invoice.invoice_number.value or "",
                    "invoice_date": invoice.invoice_date.value or "",
                    "due_date": invoice.due_date.value or "",
                    "currency": invoice.currency.value or "",
                    "subtotal": _num(invoice.subtotal.value),
                    "tax": _num(invoice.tax.value),
                    "total": _num(invoice.total.value),
                    "line_items": len(invoice.line_items),
                    "mean_confidence": f"{invoice.mean_confidence:.2f}",
                    "reconciled": "yes" if invoice.reconciled else "no",
                    "warnings": " | ".join(invoice.warnings),
                }
            )


def write_line_items_csv(invoices: Sequence[Invoice], path: Path) -> None:
    _ensure_parent(path)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=LINE_ITEM_FIELDS)
        writer.writeheader()
        for invoice in invoices:
            for item in invoice.line_items:
                writer.writerow(
                    {
                        "invoice_number": invoice.invoice_number.value or "",
                        "vendor": invoice.vendor.value or "",
                        "description": item.description,
                        "quantity": _num(item.quantity),
                        "unit_price": _num(item.unit_price),
                        "amount": _num(item.amount),
                    }
                )


def _num(value: float | None) -> str:
    return "" if value is None else f"{value:.2f}"
