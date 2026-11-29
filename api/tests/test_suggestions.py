"""Suggested totals for fields the model could not read (week 3).

A suggestion is computed, never stored: the reviewer applies it or not.
"""

from decimal import Decimal
from typing import Any

from invoice_api.schema import InvoiceExtraction
from invoice_api.suggestions import Suggestion, suggest_totals

from .test_checks import LINE_KEYS, VALID

# VALID lines: 333.50 excl. VAT, all at 20 % -> 66.70 VAT, 400.20 incl. VAT.

NO_TOTALS = {"total_excl_vat": None, "total_vat": None, "total_incl_vat": None}


def suggest(**changes: Any) -> dict[str, Suggestion]:
    return suggest_totals(InvoiceExtraction.model_validate({**VALID, **changes}))


def test_complete_invoice_gets_no_suggestion() -> None:
    assert suggest() == {}


def test_all_totals_hidden_are_computed_from_the_lines() -> None:
    assert suggest(**NO_TOTALS) == {
        "total_excl_vat": Suggestion(Decimal("333.50"), "lines"),
        "total_vat": Suggestion(Decimal("66.70"), "lines"),
        "total_incl_vat": Suggestion(Decimal("400.20"), "lines"),
    }


def test_vat_is_rounded_once_per_rate() -> None:
    lines = [
        dict(zip(LINE_KEYS, ("A", "1", "10.05", "5.5", "10.05"), strict=True)),
        dict(zip(LINE_KEYS, ("B", "1", "10.05", "5.5", "10.05"), strict=True)),
        dict(zip(LINE_KEYS, ("C", "1", "100", "20", "100.00"), strict=True)),
    ]
    # 20.10 x 5.5 % = 1.1055 -> 1.11 (rounding each line would give 0.55 + 0.55 = 1.10)
    assert suggest(**NO_TOTALS, lines=lines)["total_vat"] == Suggestion(Decimal("21.11"), "lines")


def test_two_printed_totals_give_the_third() -> None:
    # Arithmetic on what is printed beats the lines: a discount line may be unreadable.
    assert suggest(total_vat=None) == {"total_vat": Suggestion(Decimal("66.70"), "totals")}
    assert suggest(total_excl_vat=None) == {
        "total_excl_vat": Suggestion(Decimal("333.50"), "totals")
    }
    assert suggest(total_incl_vat=None) == {
        "total_incl_vat": Suggestion(Decimal("400.20"), "totals")
    }


def test_printed_totals_win_over_the_lines() -> None:
    # The page says 300 + 60 = 360 (say, a discount the lines do not show).
    result = suggest(total_excl_vat="300.00", total_vat=None, total_incl_vat="360.00")
    assert result == {"total_vat": Suggestion(Decimal("60.00"), "totals")}


def test_incl_vat_from_a_printed_and_a_computed_total_comes_from_the_lines() -> None:
    result = suggest(total_vat=None, total_incl_vat=None)
    assert result["total_vat"] == Suggestion(Decimal("66.70"), "lines")
    assert result["total_incl_vat"] == Suggestion(Decimal("400.20"), "lines")


def test_an_incomplete_line_blocks_what_depends_on_it() -> None:
    lines = [*VALID["lines"][:2], {**VALID["lines"][2], "amount": None}]
    assert suggest(**NO_TOTALS, lines=lines) == {}

    lines = [*VALID["lines"][:2], {**VALID["lines"][2], "vat_rate": None}]
    # The excl. VAT total only needs amounts; VAT, hence incl. VAT, needs every rate.
    assert suggest(**NO_TOTALS, lines=lines) == {
        "total_excl_vat": Suggestion(Decimal("333.50"), "lines")
    }


def test_no_lines_no_suggestion() -> None:
    assert suggest(**NO_TOTALS, lines=[]) == {}
