"""Render the extraction review page as standalone HTML.

The point of the page is triage: a human should be able to see, in one screen,
which fields are trustworthy and which need a second look.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Sequence

from .models import Field, Invoice

_CSS = """
:root{--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;--bg:#f6f8fb;
  --hi:#15803d;--hi-bg:#dcfce7;--mid:#b45309;--mid-bg:#fef3c7;--lo:#b91c1c;--lo-bg:#fee2e2;
  --accent:#4f46e5}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
header{background:linear-gradient(135deg,#111827 0%,#312e81 100%);color:#fff;padding:38px 40px 62px}
header .brand{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:#a5b4fc;font-weight:600}
header h1{margin:10px 0 6px;font-size:27px;letter-spacing:-.02em}
header p{margin:0;color:#c7d2fe;font-size:14px}
.wrap{max-width:1080px;margin:0 auto;padding:0 24px 64px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:-44px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:18px 20px;
  box-shadow:0 10px 30px rgba(15,23,42,.07)}
.kpi .label{font-size:11px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);font-weight:600}
.kpi .value{font-size:26px;font-weight:700;margin-top:7px;letter-spacing:-.02em}
.kpi .sub{font-size:12px;color:var(--muted);margin-top:3px}
.doc{background:#fff;border:1px solid var(--line);border-radius:16px;margin-top:22px;overflow:hidden}
.doc-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;
  padding:22px 24px;border-bottom:1px solid var(--line)}
.doc-head .vendor{font-size:18px;font-weight:700}
.doc-head .meta{color:var(--muted);font-size:13px;margin-top:4px}
.doc-head .total{text-align:right;font-size:22px;font-weight:800;white-space:nowrap}
.doc-head .total small{display:block;font-size:11px;color:var(--muted);font-weight:600;
  text-transform:uppercase;letter-spacing:.08em;margin-bottom:3px}
.doc-body{padding:22px 24px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px 26px}
.field{display:flex;justify-content:space-between;gap:12px;padding-bottom:10px;
  border-bottom:1px dashed #eef2f7}
.field .k{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;font-weight:600}
.field .v{font-weight:600;text-align:right}
.field .ev{display:block;font-size:11px;color:#94a3b8;font-weight:400;margin-top:2px;
  max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pill{display:inline-block;font-size:10px;font-weight:800;padding:2px 7px;border-radius:999px;
  margin-left:8px;vertical-align:middle}
.pill.hi{background:var(--hi-bg);color:var(--hi)}
.pill.mid{background:var(--mid-bg);color:var(--mid)}
.pill.lo{background:var(--lo-bg);color:var(--lo)}
h3{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);
  margin:26px 0 10px;font-weight:700}
table{width:100%;border-collapse:collapse;font-size:13.5px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#f8fafc;font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
tr:last-child td{border-bottom:none}
td.num{text-align:right;font-variant-numeric:tabular-nums}
th.num{text-align:right}
.warnings{margin-top:18px}
.warn{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;border-radius:10px;
  padding:10px 12px;font-size:13px;margin-top:8px}
.ok{background:#f0fdf4;border:1px solid #bbf7d0;color:#166534;border-radius:10px;
  padding:10px 12px;font-size:13px;margin-top:8px}
details{margin-top:16px}
summary{cursor:pointer;color:var(--muted);font-size:12px;font-weight:600}
pre{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px;font-size:12px;
  overflow:auto;max-height:320px;line-height:1.5}
footer{margin-top:40px;padding-top:18px;border-top:1px solid var(--line);color:var(--muted);
  font-size:12px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}
@media (max-width:820px){.kpis{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}
  header{padding:28px 22px 56px}}
"""


def _esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def _pill(confidence: float) -> str:
    if confidence >= 0.85:
        label, cls = "high", "hi"
    elif confidence >= 0.6:
        label, cls = "review", "mid"
    else:
        label, cls = "low", "lo"
    return f'<span class="pill {cls}" title="{confidence:.2f}">{label}</span>'


def _qty(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:g}"
def _money(value: float | None, currency: str | None) -> str:
    if value is None:
        return "&mdash;"
    prefix = f"{currency} " if currency else ""
    return f"{prefix}{value:,.2f}"


def _field_row(label: str, field: Field, *, money: bool = False, currency: str | None = None) -> str:
    if field.value is None:
        value = '<span class="muted">&mdash;</span>'
        confidence = '<span class="pill lo">missing</span>'
    else:
        value = _esc(_money(field.value, currency) if money else field.value)
        confidence = _pill(field.confidence)
    evidence = f'<span class="ev">{_esc(field.evidence)}</span>' if field.evidence else ""
    return (
        f'<div class="field"><span class="k">{_esc(label)}</span>'
        f'<span class="v">{value}{confidence}{evidence}</span></div>'
    )


def _line_items(invoice: Invoice) -> str:
    if not invoice.line_items:
        return '<div class="warn">No line items detected.</div>'
    rows = []
    for item in invoice.line_items:
        rows.append(
            "<tr>"
            f"<td>{_esc(item.description)}</td>"
            f'<td class="num">{_esc(_qty(item.quantity))}</td>'
            f'<td class="num">{_esc(_money(item.unit_price, None))}</td>'
            f'<td class="num">{_esc(_money(item.amount, None))}</td>'
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Description</th><th class=\"num\">Qty</th>"
        "<th class=\"num\">Unit</th><th class=\"num\">Amount</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_report(invoices: Sequence[Invoice], *, generated_at: datetime | None = None) -> str:
    generated_at = generated_at or datetime.now()
    total = len(invoices)
    mean_conf = sum(inv.mean_confidence for inv in invoices) / total if total else 0.0
    reconciled = sum(1 for inv in invoices if inv.reconciled)
    warnings = sum(len(inv.warnings) for inv in invoices)

    kpis = (
        ("Documents", f"{total:,}", "invoices processed"),
        ("Mean confidence", f"{mean_conf * 100:.0f}%", "across extracted fields"),
        ("Reconciled", f"{reconciled}/{total}", "totals add up"),
        ("Warnings", f"{warnings:,}", "items to review"),
    )
    kpi_html = "".join(
        f'<div class="kpi"><div class="label">{_esc(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{_esc(sub)}</div></div>'
        for label, value, sub in kpis
    )

    cards = []
    for invoice in invoices:
        currency = invoice.currency.value
        header = (
            '<div class="doc-head">'
            "<div>"
            f'<div class="vendor">{_esc(invoice.vendor.value or "Unknown vendor")}</div>'
            f'<div class="meta">{_esc(invoice.invoice_number.value or "no invoice number")}'
            f' &middot; {_esc(invoice.invoice_date.value or "no date")}'
            f' &middot; {_esc(invoice.source)}</div>'
            "</div>"
            '<div class="total"><small>Total</small>'
            f'{_esc(_money(invoice.total.value, currency))}</div>'
            "</div>"
        )

        grid = (
            '<div class="grid">'
            + _field_row("Invoice date", invoice.invoice_date)
            + _field_row("Due date", invoice.due_date)
            + _field_row("Currency", invoice.currency)
            + _field_row("Subtotal", invoice.subtotal, money=True, currency=currency)
            + _field_row("Tax", invoice.tax, money=True, currency=currency)
            + _field_row("Total", invoice.total, money=True, currency=currency)
            + "</div>"
        )

        if invoice.warnings:
            warn_html = "".join(f'<div class="warn">{_esc(w)}</div>' for w in invoice.warnings)
        elif invoice.reconciled:
            warn_html = '<div class="ok">Totals reconcile; no issues found.</div>'
        else:
            warn_html = ""

        cards.append(
            f'<section class="doc">{header}<div class="doc-body">{grid}'
            f"<h3>Line items</h3>{_line_items(invoice)}"
            f'<div class="warnings">{warn_html}</div>'
            f"<details><summary>Extracted text</summary><pre>{_esc(invoice.raw_text)}</pre></details>"
            "</div></section>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Invoice Extraction Review &middot; {_esc(generated_at.date().isoformat())}</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <div class="wrap" style="padding:0">
    <div class="brand">doc-extract &mdash; extraction review</div>
    <h1>Invoice extraction review</h1>
    <p>Field-level confidence, reconciled totals, and the evidence behind each value</p>
  </div>
</header>
<div class="wrap">
  <div class="kpis">{kpi_html}</div>
  {"".join(cards)}
  <footer>
    <span>Generated {_esc(generated_at.strftime("%Y-%m-%d %H:%M"))} &middot; {total} document(s)</span>
    <span>Deterministic extraction. Review anything marked low before booking.</span>
  </footer>
</div>
</body>
</html>
"""
