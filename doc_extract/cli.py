"""Command-line entry point."""

from __future__ import annotations

import argparse
import logging
from datetime import date
from pathlib import Path
from typing import Iterable

from . import __version__, llm
from .export import write_invoices_csv, write_json, write_line_items_csv
from .extract import extract_invoice
from .models import Invoice
from .pdf import extract_text, is_probably_scanned
from .report import render_report

LOG = logging.getLogger("doc_extract")
SUPPORTED = {".pdf", ".txt", ".md"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doc-extract",
        description="Extract structured invoice data from PDF and text files.",
    )
    parser.add_argument("inputs", nargs="+", help="files or directories to process")
    parser.add_argument("--out", type=Path, default=Path("out"), help="output directory")
    parser.add_argument(
        "--llm",
        action="store_true",
        help="fill missing fields with an OpenAI-compatible model (needs OPENAI_API_KEY)",
    )
    parser.add_argument("--quiet", action="store_true", help="only log errors")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def collect_files(inputs: Iterable[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_dir():
            for extension in sorted(SUPPORTED):
                files.extend(sorted(path.glob(f"*{extension}")))
        elif path.is_file():
            files.append(path)
        else:
            LOG.warning("skipping missing path: %s", raw)
    return sorted({p.resolve() for p in files})


def read_document(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix.lower() == ".pdf":
        text = extract_text(data)
        if not text and is_probably_scanned(data):
            LOG.warning("%s looks scanned; OCR is not included", path.name)
        return text
    return data.decode("utf-8", errors="replace")


def format_money(value: float | None, currency: str | None) -> str:
    if value is None:
        return "—"
    return f"{currency + ' ' if currency else ''}{value:,.2f}"


def run(args: argparse.Namespace) -> int:
    files = collect_files(args.inputs)
    if not files:
        LOG.error("no supported files found (.pdf, .txt, .md)")
        return 1

    if args.llm and not llm.available():
        LOG.warning("--llm set but OPENAI_API_KEY is missing; continuing without it")

    invoices: list[Invoice] = []
    for path in files:
        text = read_document(path)
        if not text.strip():
            LOG.warning("%s produced no text; skipped", path.name)
            continue
        invoice = extract_invoice(text, source=path.name)
        if args.llm:
            invoice = llm.refine(invoice)
        LOG.info(
            "%s: %s | %s | %s",
            path.name,
            invoice.vendor.value or "?",
            invoice.invoice_number.value or "?",
            format_money(invoice.total.value, invoice.currency.value),
        )
        invoices.append(invoice)

    if not invoices:
        LOG.error("no invoices could be read")
        return 1

    stamp = date.today().isoformat()
    args.out.mkdir(parents=True, exist_ok=True)
    json_path = args.out / f"invoices_{stamp}.json"
    csv_path = args.out / f"invoices_{stamp}.csv"
    items_path = args.out / f"line_items_{stamp}.csv"
    report_path = args.out / f"review_{stamp}.html"

    write_json(invoices, json_path)
    write_invoices_csv(invoices, csv_path)
    write_line_items_csv(invoices, items_path)
    report_path.write_text(render_report(invoices), encoding="utf-8")

    mean_conf = sum(inv.mean_confidence for inv in invoices) / len(invoices)
    reconciled = sum(1 for inv in invoices if inv.reconciled)
    warnings = sum(len(inv.warnings) for inv in invoices)

    print()
    print(f"  doc-extract {__version__}")
    print(f"  documents     {len(invoices)}")
    print(f"  reconciled    {reconciled}/{len(invoices)}")
    print(f"  mean conf.    {mean_conf * 100:.0f}%")
    print(f"  warnings      {warnings}")
    print()
    for invoice in invoices:
        flag = "" if invoice.reconciled else "  !"
        print(
            f"  {invoice.source:<22} {str(invoice.vendor.value or '?')[:26]:<26} "
            f"{format_money(invoice.total.value, invoice.currency.value):>14}  "
            f"{invoice.mean_confidence * 100:3.0f}%{flag}"
        )
    print()
    print(f"  json          {json_path}")
    print(f"  invoices      {csv_path}")
    print(f"  line items    {items_path}")
    print(f"  review        {report_path}")
    print()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        return run(args)
    except KeyboardInterrupt:
        LOG.warning("interrupted")
        return 130
