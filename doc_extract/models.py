"""The data model: every extracted value carries its own confidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Field:
    """A single extracted value plus how sure we are and why we believe it."""

    value: Any = None
    confidence: float = 0.0
    evidence: str = ""

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "confidence": round(float(self.confidence), 2),
            "evidence": self.evidence,
        }


@dataclass
class LineItem:
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "description": self.description,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "amount": self.amount,
        }


@dataclass
class Invoice:
    source: str
    vendor: Field = field(default_factory=Field)
    invoice_number: Field = field(default_factory=Field)
    invoice_date: Field = field(default_factory=Field)
    due_date: Field = field(default_factory=Field)
    currency: Field = field(default_factory=Field)
    subtotal: Field = field(default_factory=Field)
    tax: Field = field(default_factory=Field)
    total: Field = field(default_factory=Field)
    line_items: list[LineItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw_text: str = ""

    @property
    def mean_confidence(self) -> float:
        fields = [
            self.vendor,
            self.invoice_number,
            self.invoice_date,
            self.due_date,
            self.currency,
            self.subtotal,
            self.tax,
            self.total,
        ]
        scores = [f.confidence for f in fields if f.value is not None]
        return sum(scores) / len(scores) if scores else 0.0

    @property
    def reconciled(self) -> bool:
        return self.total.value is not None and not any(
            "does not match" in w or "sum to" in w for w in self.warnings
        )

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "vendor": self.vendor.to_dict(),
            "invoice_number": self.invoice_number.to_dict(),
            "invoice_date": self.invoice_date.to_dict(),
            "due_date": self.due_date.to_dict(),
            "currency": self.currency.to_dict(),
            "subtotal": self.subtotal.to_dict(),
            "tax": self.tax.to_dict(),
            "total": self.total.to_dict(),
            "line_items": [item.to_dict() for item in self.line_items],
            "warnings": list(self.warnings),
            "mean_confidence": round(self.mean_confidence, 2),
            "reconciled": self.reconciled,
        }
