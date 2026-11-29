"""Duplicate invoices: same supplier, same invoice number.

A duplicate is flagged for review, never refused: a re-sent invoice and a legitimate
re-issue look alike, the reviewer decides.

"Same supplier" must not depend on the supplier reference table: it may not know the
supplier (it is empty in production). Any one shared identifier is enough: reference
supplier, VAT number, SIRET, or name, each normalized. Recall first: a missed duplicate is
an invoice paid twice, a false alert costs one click; requiring the same invoice number
already keeps false alerts rare.

SQL narrows to the invoices with the same normalized number (a handful of rows); Python
then compares suppliers with the same normalizers as supplier matching.
"""

import re
from dataclasses import dataclass
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from invoice_api.matching import normalize_siret, normalize_vat
from invoice_api.text import normalize_text

# Same rule on both sides: Python for the new invoice, Postgres for the stored ones.
_NOT_ALNUM = r"[^0-9A-Z]"


def normalize_invoice_number(value: str) -> str:
    """Case, spaces and punctuation ignored: "fac 2026/0937" -> "FAC20260937".

    Leading zeros are kept: 937 and 0937 may be two different invoices.
    """
    return re.sub(_NOT_ALNUM, "", value.upper())


@dataclass(frozen=True)
class SupplierKey:
    """Normalized supplier identifiers of one invoice; None when absent or blank."""

    supplier_id: int | None
    vat_number: str | None
    siret: str | None
    name: str | None

    @classmethod
    def of(
        cls,
        *,
        supplier_id: int | None,
        vat_number: str | None,
        siret: str | None,
        name: str | None,
    ) -> "SupplierKey":
        # `or None`: an empty string after normalization ("" is falsy) becomes None.
        return cls(
            supplier_id=supplier_id,
            vat_number=(normalize_vat(vat_number) or None) if vat_number else None,
            siret=(normalize_siret(siret) or None) if siret else None,
            name=(normalize_text(name) or None) if name else None,
        )


def same_supplier(a: SupplierKey, b: SupplierKey) -> bool:
    pairs = (
        (a.supplier_id, b.supplier_id),
        (a.vat_number, b.vat_number),
        (a.siret, b.siret),
        (a.name, b.name),
    )
    return any(x is not None and x == y for x, y in pairs)


def duplicate_reason(
    conn: psycopg.Connection, invoice_id: UUID, supplier: SupplierKey, number: str | None
) -> str | None:
    """Review reason pointing to the oldest other invoice it duplicates, or None."""
    if not number or not (normalized := normalize_invoice_number(number)):
        return None
    cur = conn.cursor(row_factory=dict_row)  # whatever the connection's row format
    rows = cur.execute(
        "select id, supplier_id, supplier_vat_number, supplier_siret, supplier_name"
        " from invoices where id <> %s"
        " and regexp_replace(upper(invoice_number), %s, '', 'g') = %s"
        " order by created_at, id",
        (invoice_id, _NOT_ALNUM, normalized),
    ).fetchall()
    for row in rows:
        other = SupplierKey.of(
            supplier_id=row["supplier_id"],
            vat_number=row["supplier_vat_number"],
            siret=row["supplier_siret"],
            name=row["supplier_name"],
        )
        if same_supplier(supplier, other):
            return f"duplicate: same supplier and invoice number as invoice {row['id']}"
    return None
