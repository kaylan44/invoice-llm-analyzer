"""Suggested values for totals the model could not read (a stain, a torn corner).

Computed on read from the stored invoice, never stored, never applied automatically: the
reviewer applies a suggestion with a click, which is an ordinary correction (checks rerun).

Two sources, the most reliable first:
- "totals": two totals are printed, the third follows (excl. + VAT = incl.).
- "lines": computed from the line amounts and VAT rates. Assumes the lines are the whole
  invoice: a discount, shipping fee or deposit hidden by the stain would be missed.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from invoice_api.checks import lines_total, vat_from_lines
from invoice_api.schema import InvoiceExtraction

Source = Literal["totals", "lines"]


@dataclass(frozen=True)
class Suggestion:
    value: Decimal
    source: Source


def suggest_totals(e: InvoiceExtraction) -> dict[str, Suggestion]:
    """Suggestions for the missing totals only; a printed total is never second-guessed."""
    excl, vat, incl = e.total_excl_vat, e.total_vat, e.total_incl_vat
    out: dict[str, Suggestion] = {}

    # 1. Two printed totals give the third.
    if excl is None and vat is not None and incl is not None:
        out["total_excl_vat"] = Suggestion(incl - vat, "totals")
    elif vat is None and excl is not None and incl is not None:
        out["total_vat"] = Suggestion(incl - excl, "totals")
    elif incl is None and excl is not None and vat is not None:
        out["total_incl_vat"] = Suggestion(excl + vat, "totals")
    if out:
        return out

    # 2. Otherwise, from the lines.
    if excl is None and (total := lines_total(e)) is not None:
        out["total_excl_vat"] = Suggestion(total, "lines")
    if vat is None and (computed := vat_from_lines(e)) is not None:
        out["total_vat"] = Suggestion(computed, "lines")

    # 3. Incl. VAT from excl. + VAT, printed or just suggested from the lines.
    if incl is None:
        excl_value = excl if excl is not None else _value(out.get("total_excl_vat"))
        vat_value = vat if vat is not None else _value(out.get("total_vat"))
        if excl_value is not None and vat_value is not None:
            out["total_incl_vat"] = Suggestion(excl_value + vat_value, "lines")
    return out


def _value(suggestion: Suggestion | None) -> Decimal | None:
    return suggestion.value if suggestion else None
