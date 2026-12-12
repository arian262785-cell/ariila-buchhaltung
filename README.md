# Ariila Buchhaltung & Beleg-Automation

DSGVO-konformes, 100 % lokales Python-System für Mandantenabrechnung, SEPA-Mandatstracking, Beleg-Parsing (SKR03) und DATEV-Buchungsstapel-Export — entwickelt für Ariila und KMU-Mandanten (z. B. Gastronomie, Handwerk, Dienstleistung).

## Kernfunktionen

- **Mandanten- & Abo-Verwaltung (SQLite):** Monatliche Betreuungsmandate (z. B. 150,00 €/Monat), SEPA-Mandatsreferenzen und Status-Tracking.
- **Piccolo-Milano-Schutzregel (`can_release_deliverables`):** Deterministisches Freigabe-Gate — Quellcode, Admin-Rechte oder Domains werden nur freigegeben, wenn ein verifizierter Zahlungseingang (`PAID`) oder ein aktives SEPA-Lastschriftmandat vorliegt.
- **GoBD-konforme Rechnungs-Engine:** Fortlaufende Rechnungsnummern (`AR-YYYY-0001`), exakte `Decimal`-Berechnung (19 %, 7 % oder 0 % nach § 19 UStG) und automatische Mahnstufen-Erkennung.
- **Deterministischer Beleg-Parser:** Extrahiert Datum, Betrag, USt.-Satz, IBAN und SKR03-Konto aus deutschen Beleg-/OCR-Texten.
- **DATEV-CSV-Export:** Semikolon-getrennter Buchungsstapel mit deutschem Dezimalkomma, Soll/Haben-Kennzeichen (`S`/`H`), Belegdatum (`DDMM`) und SKR03-Konten.

## Schnellstart

```bash
# Beispielmandate (lokal) anlegen und Dashboard anzeigen
python3 -m ariila_buchhaltung seed-demo --db ./data/ariila_accounting.sqlite3
python3 -m ariila_buchhaltung dashboard --db ./data/ariila_accounting.sqlite3

# DATEV-Buchungsstapel exportieren
python3 -m ariila_buchhaltung export-datev --db ./data/ariila_accounting.sqlite3 --out ./data/datev_export.csv

# Tests ausführen
python3 -m unittest discover -s tests -v
```
