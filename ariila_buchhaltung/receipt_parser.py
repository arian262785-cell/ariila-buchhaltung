"""Deterministic German receipt/OCR text parser with SKR03 classification."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from .models import Receipt, quantize_eur

DATE_RE = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
AMOUNT_RE = re.compile(
    r"(?:Gesamtbetrag|Summe|Brutto|Total|Rechnungsbetrag)\s*[:=]?\s*(?:EUR|€)?\s*([0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}|[0-9]+,[0-9]{2})\s*(?:EUR|€)?",
    re.IGNORECASE,
)
IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?)\b")
VAT_7_RE = re.compile(r"\b7\s*%\s*(?:MwSt|USt)\b", re.IGNORECASE)
VAT_0_RE = re.compile(r"(?:§\s*19\s*UStG|0\s*%\s*(?:MwSt|USt)|steuerfrei)", re.IGNORECASE)
REF_RE = re.compile(r"(?:Rechnung(?:s?-?Nr\.?)?|Beleg-?Nr\.?)\s*[:#]\s*([A-Z0-9/-]{4,24})", re.IGNORECASE)

SKR03_RULES: list[tuple[tuple[str, ...], str]] = [
    (("telekom", "vodafone", "o2", "internet", "mobilfunk", "hosting", "hetzner", "vercel", "domain"), "4920"),
    (("google ads", "meta", "facebook", "instagram", "werbung", "marketing", "flyer"), "4600"),
    (("software", "adobe", "github", "openai", "figma", "lizenz", "saas", "cloud"), "4964"),
    (("büro", "papier", "toner", "amazon", "staples", "schreibwaren"), "4930"),
    (("bank", "kontoführung", "stripe", "paypal", "gebühr"), "4970"),
    (("bahn", "db ", "tankstelle", "aral", "shell", "hotel", "reise"), "4670"),
]


def classify_skr03(text: str) -> str:
    lower = text.lower()
    for keywords, account in SKR03_RULES:
        if any(k in lower for k in keywords):
            return account
    return "4980"  # Sonstiger Betriebsbedarf


def parse_receipt_text(raw_text: str, receipt_id: str) -> Receipt:
    """Parse a German receipt/invoice OCR text into a structured Receipt."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    vendor = lines[0][:80] if lines else "Unbekannter Lieferant"

    parsed_date = date.today()
    m_de = DATE_RE.search(raw_text)
    m_iso = ISO_DATE_RE.search(raw_text)
    if m_de:
        parsed_date = date(int(m_de.group(3)), int(m_de.group(2)), int(m_de.group(1)))
    elif m_iso:
        parsed_date = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))

    m_amt = AMOUNT_RE.search(raw_text)
    if not m_amt:
        raise ValueError("Kein Gesamtbetrag im Belegtext gefunden.")
    normalized_amt = m_amt.group(1).replace(".", "").replace(",", ".")
    gross_amount = quantize_eur(Decimal(normalized_amt))

    if VAT_0_RE.search(raw_text):
        vat_rate = Decimal("0.00")
    elif VAT_7_RE.search(raw_text):
        vat_rate = Decimal("0.07")
    else:
        vat_rate = Decimal("0.19")

    m_iban = IBAN_RE.search(raw_text)
    iban = m_iban.group(1).replace(" ", "") if m_iban else ""

    m_ref = REF_RE.search(raw_text)
    reference = m_ref.group(1) if m_ref else receipt_id

    return Receipt(
        receipt_id=receipt_id,
        receipt_date=parsed_date,
        vendor=vendor,
        gross_amount=gross_amount,
        vat_rate=vat_rate,
        skr03_account=classify_skr03(raw_text),
        iban=iban,
        reference=reference,
        raw_text=raw_text,
    )
