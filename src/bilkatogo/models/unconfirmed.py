"""What Bilka sent in a shape no real capture has confirmed, with a sample fit to share.

The client reads these shapes by inference, so what it reports for them may be wrong. A
sample shows how Bilka built the answer without saying whose it is or what they bought
(ADR 0010): every key is kept, a value only when it cannot identify the customer.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .base import BilkaDataClass


class UnconfirmedKind(StrEnum):
    MISSING_ITEM = "missing_item"
    """A Missing Item in the inferred shape: unavailable, not struck through (#27)."""
    ORDER_LINE = "order_line"
    """An Order Line that is struck through, tagged or unavailable, yet neither a
    Substitution nor a Missing Item as the client knows them."""
    DISCOUNT = "discount"
    """A personal offer, a voucher or a global discount (#28). Offers and the membership
    discount are captured."""
    ORDER_STATUS = "order_status"
    """An Order Status code the client does not know."""


@dataclass
class UnconfirmedShape(BilkaDataClass):
    kind: UnconfirmedKind
    sample: dict[str, Any]


# Text that is Bilka's own wording or a unit, the same for every customer.
SAFE_TEXT_KEYS = frozenset(
    {"tagline", "unavailable_reason", "unitsOfMeasure", "unitsOfMeasurePriceUnit", "family"}
)
# Numbers that name a product, an offer, a voucher or an account instead of counting
# something. A key ending in "id" or "code" is treated the same.
IDENTIFYING_NUMBER_KEYS = frozenset({"objectID", "sort", "ean", "gtin", "sku", "phone", "zip"})
# Amounts in øre and quantities stay below this; account ids, EANs and phone numbers do not.
LARGEST_NUMBER_KEPT = 1_000_000
# The fields of a line's product that say how it is priced. The rest of a product (name,
# brand, images, categories) says what was bought and is left out.
PRODUCT_KEYS = (
    "price",
    "units",
    "unitsOfMeasure",
    "unitsOfMeasurePrice",
    "unitsOfMeasureOfferPrice",
    "cpOffer",
    "cpOfferAmount",
    "cpOfferPrice",
    "multipromo",
    "offerMax",
)
DISCOUNT_SAMPLE_KEYS = (
    "price",
    "price_no_promo",
    "subtotal_no_promo",
    "promo",
    "is_member",
    "membership_offer_discount",
    "personalized_offer_discount",
    "vouchers",
    "global_discounts",
)
# An Order Status code is Bilka's label, e.g. "Pakket"; anything longer is cut.
LONGEST_STATUS_CODE = 40


def shareable(value: Any, key: str = "") -> Any:
    """`value` as it can be shared: its structure and keys, and only harmless values.

    Kept: true, false, nothing, counts and amounts, and text under `SAFE_TEXT_KEYS`. Other
    text is replaced by its length, and a number that identifies something by a note that
    there was one: a field Bilka adds is personal until shown otherwise.
    """
    if isinstance(value, dict):
        if key == "product":
            value = {name: value[name] for name in PRODUCT_KEYS if name in value}
        return {str(name): shareable(item, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [shareable(item, key) for item in value]
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        if _identifies(key) or abs(value) >= LARGEST_NUMBER_KEPT:
            return "<number>"
        return value
    if isinstance(value, str):
        if not value or key in SAFE_TEXT_KEYS:
            return value
        return f"<text, {len(value)} characters>"
    return f"<{type(value).__name__}>"


def _identifies(key: str) -> bool:
    lowered = key.lower()
    return key in IDENTIFYING_NUMBER_KEYS or lowered.endswith(("id", "code"))


def unconfirmed_line(kind: UnconfirmedKind, line: dict[str, Any]) -> UnconfirmedShape:
    return UnconfirmedShape(kind=kind, sample=shareable(line))


def unconfirmed_discount(stat: dict[str, Any]) -> UnconfirmedShape | None:
    """The Discount parts no capture has had. `promo` and `membership_offer_discount` are
    captured, and Bilka takes both off the Order Total."""
    unseen = (
        stat.get("personalized_offer_discount")
        or stat.get("vouchers")
        or stat.get("global_discounts")
    )
    if not unseen:
        return None
    sample = {key: stat[key] for key in DISCOUNT_SAMPLE_KEYS if key in stat}
    return UnconfirmedShape(kind=UnconfirmedKind.DISCOUNT, sample=shareable(sample))


def unconfirmed_status(status_code: str) -> UnconfirmedShape:
    return UnconfirmedShape(
        kind=UnconfirmedKind.ORDER_STATUS,
        sample={"status": status_code[:LONGEST_STATUS_CODE]},
    )
