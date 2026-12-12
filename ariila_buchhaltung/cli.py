"""Command-line interface for Ariila Buchhaltung."""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal
from pathlib import Path

from .datev_export import export_datev_csv
from .models import Client
from .receipt_parser import parse_receipt_text
from .storage import AccountingStore

DEFAULT_DB = Path("data/ariila_accounting.sqlite3")


def seed_demo(store: AccountingStore) -> None:
    store.upsert_client(
        Client(
            client_id="cafe-planken",
            name="Café Planken (Mannheim)",
            monthly_fee_net=Decimal("150.00"),
            vat_rate=Decimal("0.19"),
            sepa_mandate_ref="SEPA-AR-2026-001",
            sepa_mandate_active=True,
        )
    )
    store.upsert_client(
        Client(
            client_id="sun-and-green",
            name="SUN & GREEN Wärmepumpen/Solar",
            monthly_fee_net=Decimal("150.00"),
            vat_rate=Decimal("0.19"),
            sepa_mandate_ref=None,
            sepa_mandate_active=False,
        )
    )
    if not store.list_invoices():
        store.create_invoice(
            client_id="cafe-planken",
            description="Monatliche Website- & Automations-Betreuung",
            net_amount=Decimal("150.00"),
            issue_date=date(2026, 12, 1),
            status="PAID",
            paid_date=date(2026, 12, 3),
        )
        store.create_invoice(
            client_id="sun-and-green",
            description="Monatliche Website- & Automations-Betreuung",
            net_amount=Decimal("150.00"),
            issue_date=date(2026, 12, 1),
            status="OPEN",
        )
    if not store.list_receipts():
        sample_receipt = parse_receipt_text(
            "Hetzner Online GmbH\nDatum: 05.12.2026\nRechnung-Nr: H-2026-8812\nGesamtbetrag: 23,80 EUR\ninkl. 19% MwSt",
            receipt_id="REC-2026-001",
        )
        store.add_receipt(sample_receipt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ariila-buchhaltung")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("seed-demo", "dashboard"):
        p = sub.add_parser(name)
        p.add_argument("--db", default=str(DEFAULT_DB))

    p_exp = sub.add_parser("export-datev")
    p_exp.add_argument("--db", default=str(DEFAULT_DB))
    p_exp.add_argument("--out", default="data/datev_export.csv")

    args = parser.parse_args(argv)
    store = AccountingStore(args.db)

    if args.command == "seed-demo":
        seed_demo(store)
        print(f"Demo-Daten in {args.db} angelegt.")
        return 0

    if args.command == "dashboard":
        summary = store.dashboard_summary()
        print(f"Mandanten: {summary['client_count']} | MRR (Netto): {summary['mrr_net']} EUR")
        print(f"Bezahlt (Brutto): {summary['paid_gross']} EUR | Offen: {summary['open_gross']} EUR | Ausgaben: {summary['expenses_gross']} EUR")
        for cid, gate in summary["release_gates"].items():
            icon = "OK" if gate["allowed"] else "LOCKED"
            print(f"  [{icon}] {cid}: {gate['reason']}")
        return 0

    if args.command == "export-datev":
        out = export_datev_csv(store.list_invoices(), store.list_receipts(), args.out)
        print(f"DATEV-Export geschrieben: {out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
