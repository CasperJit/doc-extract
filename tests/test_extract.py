"""Unit tests for normalization and extraction.

Run with:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from doc_extract.extract import extract_invoice
from doc_extract.normalize import detect_currency, parse_date, parse_money

SAMPLE = """NORTHWIND SUPPLY CO.
1420 Commerce Way, Denver, CO 80216

INVOICE
Invoice No: INV-2026-0042
Invoice Date: 03 Dec 2026
Due Date: 02 Jan 2027

Description                       Qty     Unit      Amount
Steel shelving unit, 72in          12    145.00     1740.00
Pallet jack, 2.5 ton                2    389.50      779.00
Safety gloves, 12-pack             40      8.25      330.00

Subtotal                                               2849.00
Sales Tax (8%)                                          227.92
Total Due (USD)                                        3076.92

Payment terms: Net 30
"""

MISMATCH = """HARBOR FREIGHT PARTNERS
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


class MoneyTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_money("1740.00"), 1740.0)

    def test_currency_and_commas(self):
        self.assertEqual(parse_money("AED 4,500.50"), 4500.5)

    def test_european(self):
        self.assertEqual(parse_money("1.234,56"), 1234.56)

    def test_missing(self):
        self.assertIsNone(parse_money(None))
        self.assertIsNone(parse_money("n/a"))


class DateTests(unittest.TestCase):
    def test_day_month_year(self):
        self.assertEqual(parse_date("14/11/2026"), "2026-11-14")

    def test_iso(self):
        self.assertEqual(parse_date("2026-11-28"), "2026-11-28")

    def test_text_month(self):
        self.assertEqual(parse_date("03 Dec 2026"), "2026-12-03")

    def test_month_first(self):
        self.assertEqual(parse_date("November 5, 2026"), "2026-11-05")

    def test_garbage(self):
        self.assertIsNone(parse_date("not a date"))


class CurrencyTests(unittest.TestCase):
    def test_code(self):
        self.assertEqual(detect_currency("Total (AED) 8085.00")[0], "AED")

    def test_symbol(self):
        self.assertEqual(detect_currency("Total £335.00")[0], "GBP")

    def test_absent(self):
        self.assertIsNone(detect_currency("Total 335.00")[0])


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.invoice = extract_invoice(SAMPLE, source="sample.txt")

    def test_vendor(self):
        self.assertEqual(self.invoice.vendor.value, "NORTHWIND SUPPLY CO.")
        self.assertGreaterEqual(self.invoice.vendor.confidence, 0.6)

    def test_invoice_number(self):
        self.assertEqual(self.invoice.invoice_number.value, "INV-2026-0042")

    def test_dates(self):
        self.assertEqual(self.invoice.invoice_date.value, "2026-12-03")
        self.assertEqual(self.invoice.due_date.value, "2027-01-02")

    def test_totals(self):
        self.assertEqual(self.invoice.subtotal.value, 2849.0)
        self.assertEqual(self.invoice.tax.value, 227.92)
        self.assertEqual(self.invoice.total.value, 3076.92)

    def test_currency(self):
        self.assertEqual(self.invoice.currency.value, "USD")

    def test_line_items(self):
        self.assertEqual(len(self.invoice.line_items), 3)
        self.assertEqual(self.invoice.line_items[0].description, "Steel shelving unit, 72in")
        self.assertEqual(self.invoice.line_items[0].amount, 1740.0)

    def test_reconciled(self):
        self.assertTrue(self.invoice.reconciled)
        self.assertFalse(any("does not match" in w for w in self.invoice.warnings))


class ReconciliationTests(unittest.TestCase):
    def test_catches_line_item_mismatch(self):
        invoice = extract_invoice(MISMATCH, source="mismatch.txt")
        self.assertTrue(any("Line items sum to" in w for w in invoice.warnings))
        self.assertFalse(invoice.reconciled)

    def test_derives_missing_tax(self):
        text = (
            "Simple Co\nInvoice No: S-1\nDate: 2026-01-01\n\n"
            "Description      Qty    Unit    Amount\nWidget            1     100.00   100.00\n\n"
            "Subtotal                          100.00\nTotal Due                         100.00\n"
        )
        invoice = extract_invoice(text, source="simple.txt")
        self.assertEqual(invoice.tax.value, 0.0)
        self.assertTrue(invoice.reconciled)

    def test_headerless_line_items(self):
        text = (
            "ACME PRINT\nBill # A-1\nIssued: 2026-01-01\n\n"
            "Business cards     1     89.00     89.00\n"
            "Flyers, A5         1    145.00    145.00\n\n"
            "Subtotal   234.00\nTotal Due   234.00\n"
        )
        invoice = extract_invoice(text, source="headerless.txt")
        self.assertEqual(len(invoice.line_items), 2)
        self.assertEqual(invoice.line_items[0].amount, 89.0)
        self.assertTrue(invoice.reconciled)


if __name__ == "__main__":
    unittest.main()
