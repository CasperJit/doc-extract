"""Round-trip test for the minimal PDF reader/writer."""

from __future__ import annotations

import unittest

from doc_extract.pdf import extract_text
from tools.pdf_writer import build_pdf


class PdfTests(unittest.TestCase):
    def test_round_trip(self):
        lines = ["ACME LTD", "Invoice No: A-100", "Total Due (USD) 42.00"]
        text = extract_text(build_pdf(lines))
        for line in lines:
            self.assertIn(line, text)

    def test_empty_pdf(self):
        self.assertEqual(extract_text(b"%PDF-1.4\n%%EOF\n"), "")


if __name__ == "__main__":
    unittest.main()
