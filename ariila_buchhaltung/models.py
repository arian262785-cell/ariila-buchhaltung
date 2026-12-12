"""Domain models and deterministic financial math for Ariila Buchhaltung."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

TWO_PLACES = Decimal("0.01")


def quantize_eur(amount: Decimal | str | int | float) -> Decimal:
    """Round monetary amount deterministically to 2 decimal places (HALF_UP)."""
    return Decimal(str(amount)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Client:
    client_id: str
    name: str
    monthly_fee_net: Decimal
    vat_rate: Decimal = Decimal("0.19")
    sepa_mandate_ref: Optional[str] = None
    sepa_mandate_active: bool = False
    address: str = ""
    vat_id: str = ""


@dataclass(frozen=True)
class Invoice:
    invoice_number: str
    client_id: str
    issue_date: date
    due_date: date
    description: str
    net_amount: Decimal
    vat_rate: Decimal
    status: str = "OPEN"  # OPEN, PAID, CANCELLED
    paid_date: Optional[date] = None

    @property
    def vat_amount(self) -> Decimal:
        return quantize_eur(self.net_amount * self.vat_rate)

    @property
    def gross_amount(self) -> Decimal:
        return quantize_eur(self.net_amount + self.vat_amount)

    def dunning_level(self, as_of: date) -> str:
        """Return payment / dunning status relative to as_of date."""
        if self.status == "PAID":
            return "PAID"
        if self.status == "CANCELLED":
            return "CANCELLED"
        overdue_days = (as_of - self.due_date).days
        if overdue_days <= 0:
            return "OPEN"
        if overdue_days <= 14:
            return "OVERDUE_1"
        return "OVERDUE_2"


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    receipt_date: date
    vendor: str
    gross_amount: Decimal
    vat_rate: Decimal
    skr03_account: str
    iban: str = ""
    reference: str = ""
    raw_text: str = ""

    @property
    def net_amount(self) -> Decimal:
        divisor = Decimal("1") + self.vat_rate
        return quantize_eur(self.gross_amount / divisor)

    @property
    def vat_amount(self) -> Decimal:
        return quantize_eur(self.gross_amount - self.net_amount)


def can_release_deliverables(client: Client, invoices: list[Invoice]) -> tuple[bool, str]:
    """Piccolo-Milano Governance Gate.

    Source code, admin credentials, or production domain cutover may only be
    released when either an active SEPA direct-debit mandate exists OR at least
    one verified PAID invoice exists for the client.
    """
    if client.sepa_mandate_active and bool((client.sepa_mandate_ref or "").strip()):
        return True, f"Freigegeben: Aktives SEPA-Mandat ({client.sepa_mandate_ref})"
    paid_invoices = [inv for inv in invoices if inv.client_id == client.client_id and inv.status == "PAID"]
    if paid_invoices:
        latest = sorted(paid_invoices, key=lambda x: x.issue_date)[-1]
        return True, f"Freigegeben: Verifizierter Zahlungseingang ({latest.invoice_number})"
    return False, "GESPERRT (Piccolo-Milano-Regel): Weder Zahlungseingang noch aktives SEPA-Mandat."
