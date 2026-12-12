"""SQLite persistence layer with GoBD-compliant sequential invoice numbering."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .models import Client, Invoice, Receipt, can_release_deliverables, quantize_eur


class AccountingStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS clients (
                    client_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    monthly_fee_net TEXT NOT NULL,
                    vat_rate TEXT NOT NULL,
                    sepa_mandate_ref TEXT,
                    sepa_mandate_active INTEGER NOT NULL DEFAULT 0,
                    address TEXT NOT NULL DEFAULT '',
                    vat_id TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS invoices (
                    invoice_number TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    issue_date TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    description TEXT NOT NULL,
                    net_amount TEXT NOT NULL,
                    vat_rate TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    paid_date TEXT,
                    FOREIGN KEY (client_id) REFERENCES clients(client_id)
                );

                CREATE TABLE IF NOT EXISTS receipts (
                    receipt_id TEXT PRIMARY KEY,
                    receipt_date TEXT NOT NULL,
                    vendor TEXT NOT NULL,
                    gross_amount TEXT NOT NULL,
                    vat_rate TEXT NOT NULL,
                    skr03_account TEXT NOT NULL,
                    iban TEXT NOT NULL DEFAULT '',
                    reference TEXT NOT NULL DEFAULT '',
                    raw_text TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def upsert_client(self, client: Client) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO clients (
                    client_id, name, monthly_fee_net, vat_rate,
                    sepa_mandate_ref, sepa_mandate_active, address, vat_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(client_id) DO UPDATE SET
                    name=excluded.name,
                    monthly_fee_net=excluded.monthly_fee_net,
                    vat_rate=excluded.vat_rate,
                    sepa_mandate_ref=excluded.sepa_mandate_ref,
                    sepa_mandate_active=excluded.sepa_mandate_active,
                    address=excluded.address,
                    vat_id=excluded.vat_id
                """,
                (
                    client.client_id,
                    client.name,
                    str(quantize_eur(client.monthly_fee_net)),
                    str(client.vat_rate),
                    client.sepa_mandate_ref,
                    1 if client.sepa_mandate_active else 0,
                    client.address,
                    client.vat_id,
                ),
            )

    def list_clients(self) -> list[Client]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM clients ORDER BY name ASC").fetchall()
        return [
            Client(
                client_id=r["client_id"],
                name=r["name"],
                monthly_fee_net=Decimal(r["monthly_fee_net"]),
                vat_rate=Decimal(r["vat_rate"]),
                sepa_mandate_ref=r["sepa_mandate_ref"],
                sepa_mandate_active=bool(r["sepa_mandate_active"]),
                address=r["address"],
                vat_id=r["vat_id"],
            )
            for r in rows
        ]

    def next_invoice_number(self, year: int) -> str:
        prefix = f"AR-{year}-"
        with self._connect() as conn:
            row = conn.execute(
                "SELECT invoice_number FROM invoices WHERE invoice_number LIKE ? ORDER BY invoice_number DESC LIMIT 1",
                (f"{prefix}%",),
            ).fetchone()
        if not row:
            return f"{prefix}0001"
        last_seq = int(row["invoice_number"].split("-")[-1])
        return f"{prefix}{last_seq + 1:04d}"

    def create_invoice(
        self,
        client_id: str,
        description: str,
        net_amount: Decimal,
        vat_rate: Decimal = Decimal("0.19"),
        issue_date: Optional[date] = None,
        payment_terms_days: int = 14,
        status: str = "OPEN",
        paid_date: Optional[date] = None,
    ) -> Invoice:
        issued = issue_date or date.today()
        due = issued + timedelta(days=payment_terms_days)
        inv_num = self.next_invoice_number(issued.year)
        invoice = Invoice(
            invoice_number=inv_num,
            client_id=client_id,
            issue_date=issued,
            due_date=due,
            description=description,
            net_amount=quantize_eur(net_amount),
            vat_rate=vat_rate,
            status=status,
            paid_date=paid_date,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO invoices (
                    invoice_number, client_id, issue_date, due_date,
                    description, net_amount, vat_rate, status, paid_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice.invoice_number,
                    invoice.client_id,
                    invoice.issue_date.isoformat(),
                    invoice.due_date.isoformat(),
                    invoice.description,
                    str(invoice.net_amount),
                    str(invoice.vat_rate),
                    invoice.status,
                    invoice.paid_date.isoformat() if invoice.paid_date else None,
                ),
            )
        return invoice

    def mark_invoice_paid(self, invoice_number: str, paid_date: Optional[date] = None) -> None:
        paid = (paid_date or date.today()).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE invoices SET status = 'PAID', paid_date = ? WHERE invoice_number = ?",
                (paid, invoice_number),
            )

    def list_invoices(self) -> list[Invoice]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM invoices ORDER BY invoice_number ASC").fetchall()
        return [
            Invoice(
                invoice_number=r["invoice_number"],
                client_id=r["client_id"],
                issue_date=date.fromisoformat(r["issue_date"]),
                due_date=date.fromisoformat(r["due_date"]),
                description=r["description"],
                net_amount=Decimal(r["net_amount"]),
                vat_rate=Decimal(r["vat_rate"]),
                status=r["status"],
                paid_date=date.fromisoformat(r["paid_date"]) if r["paid_date"] else None,
            )
            for r in rows
        ]

    def add_receipt(self, receipt: Receipt) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO receipts (
                    receipt_id, receipt_date, vendor, gross_amount, vat_rate,
                    skr03_account, iban, reference, raw_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.receipt_id,
                    receipt.receipt_date.isoformat(),
                    receipt.vendor,
                    str(quantize_eur(receipt.gross_amount)),
                    str(receipt.vat_rate),
                    receipt.skr03_account,
                    receipt.iban,
                    receipt.reference,
                    receipt.raw_text,
                ),
            )

    def list_receipts(self) -> list[Receipt]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM receipts ORDER BY receipt_date ASC").fetchall()
        return [
            Receipt(
                receipt_id=r["receipt_id"],
                receipt_date=date.fromisoformat(r["receipt_date"]),
                vendor=r["vendor"],
                gross_amount=Decimal(r["gross_amount"]),
                vat_rate=Decimal(r["vat_rate"]),
                skr03_account=r["skr03_account"],
                iban=r["iban"],
                reference=r["reference"],
                raw_text=r["raw_text"],
            )
            for r in rows
        ]

    def dashboard_summary(self, as_of: Optional[date] = None) -> dict:
        today = as_of or date.today()
        clients = self.list_clients()
        invoices = self.list_invoices()
        receipts = self.list_receipts()

        mrr_net = sum((c.monthly_fee_net for c in clients), Decimal("0.00"))
        open_gross = sum((i.gross_amount for i in invoices if i.status == "OPEN"), Decimal("0.00"))
        paid_gross = sum((i.gross_amount for i in invoices if i.status == "PAID"), Decimal("0.00"))
        overdue = [i.invoice_number for i in invoices if i.dunning_level(today) in {"OVERDUE_1", "OVERDUE_2"}]
        expenses_gross = sum((r.gross_amount for r in receipts), Decimal("0.00"))

        gates = {}
        for c in clients:
            allowed, reason = can_release_deliverables(c, invoices)
            gates[c.client_id] = {"allowed": allowed, "reason": reason}

        return {
            "client_count": len(clients),
            "mrr_net": quantize_eur(mrr_net),
            "paid_gross": quantize_eur(paid_gross),
            "open_gross": quantize_eur(open_gross),
            "overdue_invoices": overdue,
            "expenses_gross": quantize_eur(expenses_gross),
            "release_gates": gates,
        }
