"""DATEV-compatible semicolon CSV exporter (SKR03)."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from .models import Invoice, Receipt, quantize_eur

DATEV_HEADERS = [
    "Umsatz (ohne Soll/Haben-Kz)",
    "Soll/Haben-Kennzeichen",
    "WKZ Umsatz",
    "Konto",
    "Gegenkonto (ohne BU-Schlüssel)",
    "BU-Schlüssel",
    "Belegdatum",
    "Belegfeld 1",
    "Buchungstext",
]


def _fmt_eur(value: Decimal) -> str:
    return f"{quantize_eur(value):.2f}".replace(".", ",")


def _bu_key_income(vat_rate: Decimal) -> str:
    if vat_rate == Decimal("0.19"):
        return "3"
    if vat_rate == Decimal("0.07"):
        return "2"
    return ""


def _bu_key_expense(vat_rate: Decimal) -> str:
    if vat_rate == Decimal("0.19"):
        return "9"
    if vat_rate == Decimal("0.07"):
        return "8"
    return ""


def export_datev_csv(
    invoices: list[Invoice],
    receipts: list[Receipt],
    output_path: str | Path,
    bank_account: str = "1200",
    revenue_account_19: str = "8400",
    revenue_account_0: str = "8195",
) -> Path:
    """Export invoices and receipts into a DATEV-compatible SKR03 CSV."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(DATEV_HEADERS)

        for inv in invoices:
            if inv.status == "CANCELLED":
                continue
            rev_acc = revenue_account_19 if inv.vat_rate > 0 else revenue_account_0
            writer.writerow(
                [
                    _fmt_eur(inv.gross_amount),
                    "S",
                    "EUR",
                    bank_account,
                    rev_acc,
                    _bu_key_income(inv.vat_rate),
                    inv.issue_date.strftime("%d%m"),
                    inv.invoice_number,
                    f"{inv.client_id}: {inv.description}"[:60],
                ]
            )

        for rec in receipts:
            writer.writerow(
                [
                    _fmt_eur(rec.gross_amount),
                    "H",
                    "EUR",
                    rec.skr03_account,
                    bank_account,
                    _bu_key_expense(rec.vat_rate),
                    rec.receipt_date.strftime("%d%m"),
                    rec.reference[:36],
                    f"{rec.vendor}"[:60],
                ]
            )

    return out
