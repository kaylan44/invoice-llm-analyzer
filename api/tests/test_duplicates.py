"""Duplicate detection rules, without the database."""

import pytest

from invoice_api.duplicates import SupplierKey, normalize_invoice_number, same_supplier


@pytest.mark.parametrize(
    "raw", ["FAC-2026-0937", "fac-2026-0937", "FAC 2026 0937", "FAC/2026/0937", " FAC.2026.0937 "]
)
def test_invoice_number_ignores_case_spaces_and_punctuation(raw: str) -> None:
    assert normalize_invoice_number(raw) == "FAC20260937"


def test_invoice_number_keeps_leading_zeros() -> None:
    # "0937" and "937" may be two different invoices: not merged.
    assert normalize_invoice_number("FAC-937") != normalize_invoice_number("FAC-0937")


BONNIN = SupplierKey.of(
    supplier_id=None, vat_number="FR71787234301", siret="78723430198055", name="Bonnin"
)


@pytest.mark.parametrize(
    "other",
    [
        SupplierKey.of(supplier_id=None, vat_number="fr 71 787 234 301", siret=None, name=None),
        SupplierKey.of(supplier_id=None, vat_number=None, siret="787 234 301 98055", name=None),
        SupplierKey.of(supplier_id=None, vat_number=None, siret=None, name="BONNIN"),
    ],
    ids=["vat", "siret", "name"],
)
def test_one_shared_identifier_is_enough(other: SupplierKey) -> None:
    assert same_supplier(BONNIN, other)
    assert same_supplier(other, BONNIN)  # symmetric


def test_same_reference_supplier() -> None:
    a = SupplierKey.of(supplier_id=7, vat_number=None, siret=None, name="Papeterie du Rhône")
    b = SupplierKey.of(supplier_id=7, vat_number=None, siret=None, name="PDR")
    assert same_supplier(a, b)


def test_different_suppliers() -> None:
    other = SupplierKey.of(
        supplier_id=None, vat_number="FR21842157398", siret=None, name="Papeterie du Rhône SAS"
    )
    assert not same_supplier(BONNIN, other)


def test_missing_values_never_match() -> None:
    empty = SupplierKey.of(supplier_id=None, vat_number=None, siret=None, name=None)
    assert not same_supplier(empty, empty)
    blank = SupplierKey.of(supplier_id=None, vat_number=" ", siret="", name="  ")
    assert not same_supplier(blank, blank)
