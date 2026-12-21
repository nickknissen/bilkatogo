from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .base import BilkaDataClass
from .money import discount, kroner
from .order import OrderStatus, PickupPoint, PickupSlot
from .product import size_of
from .unconfirmed import (
    UnconfirmedKind,
    UnconfirmedShape,
    shareable,
    unconfirmed_discount,
    unconfirmed_line,
    unconfirmed_status,
)

_LOGGER = logging.getLogger(__name__)

SUBSTITUTED_TAGLINE = "erstattet"
SOLD_OUT_TAGLINE = "udsolgt"

# A line Bilka packed none of is captured (`_is_sold_out`). A line packed partly short is not:
# its shape is inferred from a synthetic fixture, and such a Missing Item is logged with its
# raw line until a real capture confirms the shape.
MISSING_ITEM_SHAPE_ISSUE = "https://github.com/nickknissen/bilkatogo/issues/27"


@dataclass
class Substitution(BilkaDataClass):
    original_product: str
    original_article_number: str
    original_size: str
    ordered_quantity: int
    original_price: Decimal
    original_line_total: Decimal
    replacement_product: str
    replacement_article_number: str
    replacement_size: str
    quantity: int
    replacement_price: Decimal
    replacement_line_total: Decimal
    _raw: dict[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Substitution:
        """Build from an Order Line that `_classify` found to be a Substitution.

        The Replacement Product's line total is what the customer pays for it, which can be
        less than its Price: Bilka charges the Original Product's price for a dearer one.
        The Original Product's line total is what it cost as ordered, and is not paid.
        """
        replacement = data["children"][0]
        return cls(
            _raw=data,
            original_product=_product_name(data),
            original_article_number=_article_number(data),
            original_size=_size(data),
            ordered_quantity=int(data.get("quantity") or 0),
            original_price=kroner((data.get("product") or {}).get("price")),
            original_line_total=kroner(data.get("amount")),
            replacement_product=_product_name(replacement),
            replacement_article_number=_article_number(replacement),
            replacement_size=_size(replacement),
            quantity=int(replacement.get("quantity") or 0),
            replacement_price=kroner((replacement.get("product") or {}).get("price")),
            replacement_line_total=kroner(replacement.get("amount")),
        )


@dataclass
class MissingItem(BilkaDataClass):
    product: str
    article_number: str
    ordered_quantity: int
    missing_quantity: int
    """Provisional when Bilka packed only some of the line: no capture shows where it says
    how many (#27). All of the line is missing when it packed none, which is captured."""
    price: Decimal
    line_total: Decimal
    _raw: dict[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MissingItem:
        """Build from an Order Line that `_classify` found to be a Missing Item.

        The line total is Bilka's `amount`. On a line Bilka packed none of it is what the
        line cost as ordered, and is not paid.
        """
        ordered = int(data.get("quantity") or 0)
        missing = _quantity(data.get("unavailable_quantity"))
        return cls(
            _raw=data,
            product=_product_name(data),
            article_number=_article_number(data),
            ordered_quantity=ordered,
            missing_quantity=missing if 0 < missing < ordered else ordered,
            price=kroner((data.get("product") or {}).get("price")),
            line_total=kroner(data.get("amount")),
        )


@dataclass
class OrderLine(BilkaDataClass):
    category: str
    article_number: str
    product: str
    quantity: int
    line_total: Decimal
    substituted: bool
    unavailable_reason: str | None
    """Bilka's reason on a line it could not supply as ordered, e.g. "Udsolgt"; None on
    every other line, and on a line it packed none of (see `MissingItem`)."""
    _raw: dict[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], category: str = "", *, substituted: bool = False
    ) -> OrderLine:
        return cls(
            _raw=data,
            category=category,
            article_number=_article_number(data),
            product=_product_name(data),
            quantity=int(data.get("quantity") or 0),
            line_total=kroner(data.get("amount")),
            substituted=substituted,
            unavailable_reason=data.get("unavailable_reason") or None,
        )


@dataclass
class OrderDetails(BilkaDataClass):
    order_number: str
    status: OrderStatus
    status_code: str
    pickup_slot: PickupSlot | None
    pickup_point: PickupPoint | None
    home_delivery: bool
    pickup_code: str | None
    order_total: Decimal
    ordered_total: Decimal
    packing_change: Decimal
    deposit: Decimal
    service_fee: Decimal
    packaging: Decimal
    delivery_fee: Decimal
    discount: Decimal
    lines: list[OrderLine]
    substitutions: list[Substitution]
    missing_items: list[MissingItem]
    _raw: dict[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderDetails:
        """Build from Bilka's `order` of `OrderDetails`.

        The Packing Change is added up from the Order Lines: each Replacement Product's line
        total less its Original Product's, less the line total of each line Bilka packed none
        of. The Ordered Total is the Order Total without it. Bilka's `orderedPrice` in the
        order history is not used: it runs above what the lines add up to on an Order with
        Offers. A Missing Item of the inferred shape (see `MISSING_ITEM_SHAPE_ISSUE`) is left
        out, as what its `amount` holds is not known.
        """
        status_code = data.get("status") or ""
        address = data.get("deliveryAddress")
        stat = data.get("stat") or {}
        raw_lines = _raw_lines(data)
        order_number = str(data["orderId"])
        lines: list[OrderLine] = []
        substitutions: list[Substitution] = []
        missing_items: list[MissingItem] = []
        packing_change = Decimal(0).scaleb(-2)
        for category, raw_line in raw_lines:
            kind = _classify(raw_line)
            if isinstance(kind, Substitution):
                substitutions.append(kind)
                packing_change += kind.replacement_line_total - kind.original_line_total
            elif isinstance(kind, MissingItem):
                missing_items.append(kind)
                if _is_sold_out(raw_line):
                    packing_change -= kind.line_total
                else:
                    _LOGGER.warning(
                        "Order %s: %s is a Missing Item whose shape is not yet confirmed; "
                        "please share this line, which leaves out what it is, on %s: %s",
                        order_number,
                        kind.product,
                        MISSING_ITEM_SHAPE_ISSUE,
                        _json(shareable(raw_line)),
                    )
            elif raw_line.get("unavailable_reason"):
                _LOGGER.warning(
                    "Order %s: %s is unavailable (%s) but neither a Substitution nor a "
                    "Missing Item: %s",
                    order_number,
                    _product_name(raw_line),
                    raw_line.get("unavailable_reason"),
                    _json(shareable(raw_line)),
                )
            substituted = isinstance(kind, Substitution)
            lines.append(OrderLine.from_dict(raw_line, category, substituted=substituted))
        order_total = kroner(data.get("price"))
        return cls(
            _raw=data,
            order_number=order_number,
            status=OrderStatus.from_code(status_code),
            status_code=status_code,
            pickup_slot=PickupSlot.from_dict(data),
            pickup_point=PickupPoint.from_order(address) if address else None,
            home_delivery=bool((address or {}).get("home_delivery", False)),
            pickup_code=str(code) if (code := (address or {}).get("order_pickup_code")) else None,
            order_total=order_total,
            ordered_total=order_total - packing_change,
            packing_change=packing_change,
            deposit=kroner(stat.get("deposit")),
            service_fee=kroner(stat.get("packing")),
            packaging=kroner(stat.get("packaging_price")),
            delivery_fee=kroner(stat.get("delivery_price")),
            discount=discount(stat),
            lines=lines,
            substitutions=substitutions,
            missing_items=missing_items,
        )

    @property
    def unconfirmed(self) -> list[UnconfirmedShape]:
        """What Bilka sent about this Order in a shape no capture has confirmed, each with a
        sample that leaves out who the customer is and what they bought.

        What the client reports for these may be wrong. The samples are for reporting the
        shape, so that it can be confirmed.
        """
        data = self._raw or {}
        found: list[UnconfirmedShape] = []
        if self.status is OrderStatus.UNKNOWN:
            found.append(unconfirmed_status(self.status_code))
        for _, line in _raw_lines(data):
            kind = _classify(line)
            if isinstance(kind, MissingItem) and not _is_sold_out(line):
                found.append(unconfirmed_line(UnconfirmedKind.MISSING_ITEM, line))
            elif kind is None and (
                line.get("strikethrough") or line.get("tagline") or line.get("unavailable_reason")
            ):
                found.append(unconfirmed_line(UnconfirmedKind.ORDER_LINE, line))
        if discount_shape := unconfirmed_discount(data.get("stat") or {}):
            found.append(discount_shape)
        return found


def _raw_lines(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Each of Bilka's order lines with the headline of its group."""
    return [
        (group.get("headline") or "", line)
        for group in data.get("lines") or []
        for block in group.get("lines") or []
        for line in block.get("orderlines") or []
    ]


def _classify(data: dict[str, Any]) -> Substitution | MissingItem | None:
    """Decide once what an Order Line is: a Substitution, a Missing Item, or neither.

    A Substitution is struck through, tagged "erstattet" and has its Replacement Product as
    a child. A Missing Item has no child and is either struck through and tagged "udsolgt"
    (captured: none of it was packed) or unavailable with no Replacement Product (inferred).
    """
    children = data.get("children")
    if data.get("strikethrough") and data.get("tagline") == SUBSTITUTED_TAGLINE and children:
        return Substitution.from_dict(data)
    if _is_sold_out(data):
        return MissingItem.from_dict(data)
    if data.get("unavailable_reason") and not data.get("replacement") and not children:
        return MissingItem.from_dict(data)
    return None


def _is_sold_out(data: dict[str, Any]) -> bool:
    """Whether Bilka marks the Order Line as one it packed none of, as captured 2026-12-20:
    struck through, tagged "udsolgt", no child, `unavailable_reason` empty and `quantity` and
    `amount` still as ordered."""
    return bool(
        data.get("strikethrough")
        and data.get("tagline") == SOLD_OUT_TAGLINE
        and not data.get("children")
    )


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _product_name(data: dict[str, Any]) -> str:
    return (data.get("product") or {}).get("name") or ""


def _article_number(data: dict[str, Any]) -> str:
    return str((data.get("product") or {}).get("objectID") or "")


def _size(data: dict[str, Any]) -> str:
    return size_of(data.get("product") or {}) or ""


def _quantity(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0
