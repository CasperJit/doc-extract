"""Generate the sample invoice set.

Run:  python tools/make_samples.py
"""

from __future__ import annotations

from pathlib import Path

from pdf_writer import write_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

NORTHWIND = [
    "NORTHWIND SUPPLY CO.",
    "1420 Commerce Way, Denver, CO 80216",
    "sales@northwindsupply.example | +1 303 555 0142",
    "",
    "INVOICE",
    "Invoice No: INV-2026-0042",
    "Invoice Date: 03 Dec 2026",
    "Due Date: 02 Jan 2027",
    "",
    "Description                       Qty     Unit      Amount",
    "Steel shelving unit, 72in          12    145.00     1740.00",
    "Pallet jack, 2.5 ton                2    389.50      779.00",
    "Safety gloves, 12-pack             40      8.25      330.00",
    "",
    "Subtotal                                               2849.00",
    "Sales Tax (8%)                                          227.92",
    "Total Due (USD)                                        3076.92",
    "",
    "Payment terms: Net 30",
]

APEX = [
    "APEX DIGITAL SERVICES FZ-LLC",
    "Dubai Internet City, Dubai, UAE",
    "TRN: 100123456700003",
    "",
    "TAX INVOICE",
    "Invoice #: ADS-2026-118",
    "Issue Date: 2026-11-28",
    "Due: 2026-12-28",
    "",
    "Item                          Qty    Rate (AED)   Amount (AED)",
    "Website maintenance             1      4500.00         4500.00",
    "Managed hosting, 12 months      1      1200.00         1200.00",
    "SEO retainer - November         1      2000.00         2000.00",
    "",
    "Subtotal (AED)                                        7700.00",
    "VAT 5%                                                 385.00",
    "Total (AED)                                           8085.00",
]

BRIGHTLINE = """Brightline Logistics Ltd
Unit 7, Riverside Park, Manchester M17 1AB

INVOICE
Invoice Number: BL-88421
Date: 14/11/2026
Due Date: 14/12/2026

Description                        Qty     Price      Amount
Pallet collection, 3 drops           1    240.00      240.00
Waiting time, 2 hours                1     95.00       95.00

Subtotal                                              335.00
Total Due (GBP)                                       335.00
"""

ACME = """ACME PRINT & DESIGN
hello@acmeprint.example

Bill #  P-7781
Issued: November 5, 2026
Payment due: December 5, 2026

500x business cards, matte          1     89.00       89.00
1000x flyers, A5                    1    145.00      145.00

Subtotal    234.00
Tax    0.00
Amount Due (USD)    234.00
"""

HARBOR = """HARBOR FREIGHT PARTNERS
88 Dockside Road, Rotterdam

INVOICE
Invoice No: HFP-2026-77
Invoice Date: 2026-10-30

Description                  Qty      Unit       Amount
Container handling             3     450.00      1350.00
Storage, 12 days               1     280.00       280.00

Subtotal                                          1730.00
VAT 21%                                            363.30
Total Due (EUR)                                   2093.30
"""


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    write_pdf(SAMPLES / "invoice_001_northwind.pdf", NORTHWIND)
    write_pdf(SAMPLES / "invoice_002_apex.pdf", APEX)
    (SAMPLES / "invoice_003_brightline.txt").write_text(BRIGHTLINE, encoding="utf-8")
    (SAMPLES / "invoice_004_acme.txt").write_text(ACME, encoding="utf-8")
    (SAMPLES / "invoice_005_harbor.txt").write_text(HARBOR, encoding="utf-8")
    print(f"wrote 5 samples to {SAMPLES}")


if __name__ == "__main__":
    main()
