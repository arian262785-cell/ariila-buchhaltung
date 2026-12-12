"""Unit tests for Ariila Buchhaltung & Beleg-Automation."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from ariila_buchhaltung.datev_export import export_datev_csv
from ariila_buchhaltung.models import Client, can_release_deliverables
from ariila_buchhaltung.receipt_parser import parse_receipt_text
from ariila_buchhaltung.storage import AccountingStore


class TestAriilaBuchhaltung(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        self.store = AccountingStore(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_piccolo_milano_gate_blocks_unpaid_without_sepa(self) -> None:
        client = Client(
            client_id="new-lead",
            name="Unbezahlter Kunde",
            monthly_fee_net=Decimal("150.00"),
            sepa_mandate_active=False,
        )
        self.store.upsert_client(client)
        self.store.create_invoice(
            client_id="new-lead",
            description="Website-Betreuung",
            net_amount=Decimal("150.00"),
            issue_date=date(2026, 12, 1),
            status="OPEN",
        )
        allowed, reason = can_release_deliverables(client, self.store.list_invoices())
        self.assertFalse(allowed)
        self.assertIn("GESPERRT", reason)

    def test_piccolo_milano_gate_allows_sepa_or_paid(self) -> None:
        c_sepa = Client(
            client_id="cafe-planken",
            name="Café Planken",
            monthly_fee_net=Decimal("150.00"),
            sepa_mandate_ref="SEPA-2026-001",
            sepa_mandate_active=True,
        )
        allowed, _ = can_release_deliverables(c_sepa, [])
        self.assertTrue(allowed)

        c_paid = Client(
            client_id="sun-green",
            name="SUN & GREEN",
            monthly_fee_net=Decimal("150.00"),
            sepa_mandate_active=False,
        )
        self.store.upsert_client(c_paid)
        inv = self.store.create_invoice(
            client_id="sun-green",
            description="Website-Betreuung",
            net_amount=Decimal("150.00"),
            issue_date=date(2026, 12, 1),
        )
        self.store.mark_invoice_paid(inv.invoice_number, date(2026, 12, 5))
        allowed_paid, _ = can_release_deliverables(c_paid, self.store.list_invoices())
        self.assertTrue(allowed_paid)

    def test_sequential_gobd_invoice_numbers_and_vat_math(self) -> None:
        self.store.upsert_client(Client("c1", "Mandant 1", Decimal("150.00")))
        inv1 = self.store.create_invoice("c1", "Monat 1", Decimal("150.00"), issue_date=date(2026, 11, 1))
        inv2 = self.store.create_invoice("c1", "Monat 2", Decimal("150.00"), issue_date=date(2026, 12, 1))
        self.assertEqual(inv1.invoice_number, "AR-2026-0001")
        self.assertEqual(inv2.invoice_number, "AR-2026-0002")
        self.assertEqual(inv1.vat_amount, Decimal("28.50"))
        self.assertEqual(inv1.gross_amount, Decimal("178.50"))
        self.assertEqual(inv1.dunning_level(date(2026, 12, 12)), "OVERDUE_2")

    def test_receipt_parser_and_datev_export(self) -> None:
        raw = (
            "GitHub Inc. Cloud Services\n"
            "Rechnung-Nr: GH-2026-442\n"
            "Datum: 10.12.2026\n"
            "IBAN: DE89 3704 0044 0532 0130 00\n"
            "Gesamtbetrag: 119,00 EUR\n"
        )
        receipt = parse_receipt_text(raw, "REC-1")
        self.assertEqual(receipt.vendor, "GitHub Inc. Cloud Services")
        self.assertEqual(receipt.receipt_date, date(2026, 12, 10))
        self.assertEqual(receipt.gross_amount, Decimal("119.00"))
        self.assertEqual(receipt.net_amount, Decimal("100.00"))
        self.assertEqual(receipt.skr03_account, "4964")
        self.assertEqual(receipt.iban, "DE89370400440532013000")

        self.store.upsert_client(Client("cafe-planken", "Café Planken", Decimal("150.00")))
        self.store.create_invoice("cafe-planken", "Betreuung Dez", Decimal("150.00"), issue_date=date(2026, 12, 1))
        self.store.add_receipt(receipt)

        csv_path = Path(self.tmp.name) / "datev.csv"
        export_datev_csv(self.store.list_invoices(), self.store.list_receipts(), csv_path)
        content = csv_path.read_text(encoding="utf-8")
        self.assertIn("178,50;S;EUR;1200;8400;3;0112;AR-2026-0001", content)
        self.assertIn("119,00;H;EUR;4964;1200;9;1012;GH-2026-442", content)


if __name__ == "__main__":
    unittest.main()
