# doc-extract

Turn invoices into validated, structured data.

Reads text or PDF invoices, extracts the fields that matter, **scores its own
confidence**, reconciles the totals, and produces a review page a human can
check in seconds.

![Extraction review](docs/preview.png)

## Sample run

```
documents     5
reconciled    4/5
mean conf.    91%
warnings      1
```

The one warning is intentional: `invoice_005_harbor.txt` has line items that
sum to 1,630.00 while the subtotal says 1,730.00. The pipeline catches it and
marks the document as not reconciled instead of quietly returning bad numbers.

## What it extracts

| Field | Strategy |
|---|---|
| Vendor | `Vendor:` / `From:` labels first, then the first company-like line |
| Invoice number | Label + pattern, must contain a digit |
| Invoice date / due date | Label-aware date parsing, `Net 30` fallback |
| Currency | ISO code (`AED`, `USD`, `GBP`…) before symbols |
| Subtotal / tax / total | Label-anchored amounts, last value on the line |
| Line items | Header-driven table parsing, works without a header too |

Every value carries:

- **confidence** (0–1) — high / review / low
- **evidence** — the source line it came from

## Quick start

Requires Python 3.10+. **No third-party packages.**

```bash
python tools/make_samples.py          # generate 5 sample invoices
python -m doc_extract samples --out out
```

Open `out/review_YYYY-MM-DD.html`.

## Outputs

| File | Contents |
|---|---|
| `invoices_*.json` | Full nested result with confidence and evidence |
| `invoices_*.csv` | One row per invoice, Excel-friendly (UTF-8 BOM) |
| `line_items_*.csv` | One row per line item |
| `review_*.html` | Self-contained review page |

## CLI

| Flag | Default | Meaning |
|---|---|---|
| `inputs` | required | Files or directories (`.pdf`, `.txt`, `.md`) |
| `--out DIR` | `out` | Output directory |
| `--llm` | off | Fill missing fields with an LLM (needs a key) |
| `--quiet` | off | Only errors |

```bash
python -m doc_extract samples
python -m doc_extract samples/invoice_002_apex.pdf --out results
```

## How it works

```
PDF ──► pdf.extract_text ──┐
                           ├──► extract_invoice ──► reconcile ──► JSON / CSV
TXT ──► read_text ─────────┘         │                              │
                                     └──► optional LLM fallback     └──► review.html
```

1. **Read.** PDFs go through a small content-stream reader; text files are read
   directly.
2. **Extract.** Labels first, position second. Each field keeps its evidence.
3. **Reconcile.** Cross-check `subtotal + tax == total` and
   `sum(line items) == subtotal`, then adjust confidence.
4. **Export.** JSON, two CSVs, and a self-contained HTML review page.

## Design decisions

**Confidence is the product.** Any extractor can return a number. The useful
thing is knowing which numbers to trust. A labelled field scores ~0.95, a
positional guess ~0.6, and a derived value ~0.7. A human reviews only the amber
and red cells.

**Reconcile instead of hoping.** The totals are a checksum. If the line items
don't add up to the subtotal, the document is flagged. This catches OCR noise,
missing rows, and genuinely wrong invoices.

**Deterministic first, LLM second.** The parser handles ordinary invoices with
no API cost, no latency, and no data leaving the machine. The LLM is an opt-in
fallback that only fills fields that are still missing, and everything it
supplies is tagged 0.7 so it still gets reviewed.

**No header? Still parse.** Plenty of real invoices omit the column header.
When there is no header line, the parser starts at the first row-shaped line
instead of returning nothing.

**No OCR.** This reads text-based PDFs. Scanned documents need OCR, which is a
different (and much heavier) dependency; the tool warns instead of pretending.

**Zero dependencies.** Everything is standard library, including the PDF text
reader and the PDF writer used for sample fixtures. It runs anywhere Python
runs.

## Optional LLM fallback

```bash
export OPENAI_API_KEY=sk-...
export DOC_EXTRACT_MODEL=gpt-4o-mini        # optional
export OPENAI_BASE_URL=https://api.openai.com/v1   # optional, any compatible API
python -m doc_extract samples --llm
```

If the call fails, the run continues with the deterministic result. The LLM
never overwrites a value that was already found.

## Limits

- Scanned PDFs (images) are not supported; OCR is not included.
- Highly irregular multi-column layouts may need the LLM fallback.
- Exotic PDF fonts (CID/Identity-H without a ToUnicode map) can produce garbled
  text; the confidence scores will show it.
- This is an extraction tool, not accounting software.

## Tests

```bash
python -m unittest discover -s tests -v
```

24 tests cover money/date/currency parsing, labelled and positional extraction,
headerless tables, reconciliation (including a deliberate mismatch), and a
PDF write→read round trip.

## Extending

- **OCR:** feed page images to Tesseract, then reuse `extract_invoice`.
- **Vendor templates:** pin a known layout's anchors to push confidence to 1.0.
- **Batch ingestion:** watch a folder or an inbox and emit one row per file.

## License

MIT — see `LICENSE`.
