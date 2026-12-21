import copy
import json
from typing import Any

import pytest

from bilkatogo import Order, OrderDetails, UnconfirmedKind
from bilkatogo.models.unconfirmed import shareable
from tests.fake_bilka import load_fixture


def details(name: str) -> dict[str, Any]:
    return copy.deepcopy(load_fixture(name)["order"])


def kinds(order: OrderDetails | Order) -> list[UnconfirmedKind]:
    return [shape.kind for shape in order.unconfirmed]


@pytest.mark.parametrize(
    "fixture",
    [
        "order_details_plain.json",
        "order_details_captured.json",
        "order_details_substituted.json",
        "order_details_substituted_captured.json",
        "order_details_sold_out_and_substituted_captured.json",
    ],
)
def test_orders_in_captured_shapes_have_nothing_unconfirmed(fixture: str) -> None:
    assert OrderDetails.from_dict(details(fixture)).unconfirmed == []


def test_a_missing_item_in_the_inferred_shape_is_unconfirmed() -> None:
    order = OrderDetails.from_dict(details("order_details_missing.json"))

    assert kinds(order) == [UnconfirmedKind.MISSING_ITEM] * len(order.missing_items)
    shape = order.unconfirmed[0]
    assert shape.sample["unavailable_reason"] == "Udsolgt"
    assert shape.sample["quantity"] == order.missing_items[0].ordered_quantity
    assert shape.sample["unavailable_quantity"] == order.missing_items[0].missing_quantity


def test_a_struck_through_line_with_an_unknown_tagline_is_unconfirmed() -> None:
    data = details("order_details_sold_out_and_substituted_captured.json")
    sold_out = next(
        line
        for group in data["lines"]
        for block in group["lines"]
        for line in block["orderlines"]
        if line.get("tagline") == "udsolgt"
    )
    sold_out["tagline"] = "delvist leveret"

    [shape] = OrderDetails.from_dict(data).unconfirmed

    assert shape.kind is UnconfirmedKind.ORDER_LINE
    assert shape.sample["tagline"] == "delvist leveret"
    assert shape.sample["strikethrough"] is True


@pytest.mark.parametrize(
    "stat",
    [
        {"personalized_offer_discount": 125},
        {"vouchers": [{"amount": 5000, "code": "JUL2026", "voucherId": 77}]},
        {"global_discounts": [{"amount": 1000, "title": "Kun til dig"}]},
    ],
    ids=["personal_offer", "voucher", "global_discount"],
)
def test_discounts_no_capture_has_had_are_unconfirmed(stat: dict[str, Any]) -> None:
    data = details("order_details_captured.json")
    data["stat"].update(stat)

    [shape] = OrderDetails.from_dict(data).unconfirmed

    assert shape.kind is UnconfirmedKind.DISCOUNT
    assert shape.sample["price"] == data["stat"]["price"]
    assert set(stat) <= set(shape.sample)


def test_offers_and_the_membership_discount_are_confirmed() -> None:
    data = details("order_details_substituted_captured.json")
    assert data["stat"]["promo"] > 0
    assert data["stat"]["membership_offer_discount"] > 0

    assert OrderDetails.from_dict(data).unconfirmed == []


def test_an_unknown_order_status_is_unconfirmed_on_the_order_and_its_details() -> None:
    data = details("order_details_plain.json")
    data["status"] = "Delvist pakket"
    history = copy.deepcopy(load_fixture("order_history.json")["orders"][0])
    history["status"] = "Delvist pakket"

    for order in (OrderDetails.from_dict(data), Order.from_dict(history)):
        [shape] = order.unconfirmed
        assert shape.kind is UnconfirmedKind.ORDER_STATUS
        assert shape.sample == {"status": "Delvist pakket"}


def test_an_order_with_a_known_status_has_nothing_unconfirmed() -> None:
    history = load_fixture("order_history.json")["orders"][0]

    assert Order.from_dict(history).unconfirmed == []


# What a sample may hold (ADR 0010).

PERSONAL_LINE = {
    "quantity": 3,
    "amount": 4500,
    "picked_quantity": 2,
    "strikethrough": True,
    "tagline": "delvist leveret",
    "unavailable_reason": "udsolgt",
    "comment": "Ring på hos naboen, Hanne i nr. 12",
    "sort": 314233191,
    "pickedBy": "Medarbejder Eksempel",
    "customerId": 1234,
    "pickup_code": 4321,
    "replacement": None,
    "discounts": [{"title": "3 for 40", "amount": 500, "cpOfferId": 9988, "family": "multi"}],
    "product": {
        "objectID": 18364,
        "name": "Æbleskiver 20 stk",
        "brand": "Karen Volf",
        "price": 1500,
        "units": 400,
        "unitsOfMeasure": "g",
        "images": ["https://example.invalid/aebleskiver.jpg"],
    },
    "children": [{"quantity": 1, "amount": 1500, "product": {"name": "Andet", "price": 1500}}],
}


def test_a_sample_keeps_structure_counts_amounts_and_bilkas_own_wording() -> None:
    assert shareable(PERSONAL_LINE) == {
        "quantity": 3,
        "amount": 4500,
        "picked_quantity": 2,
        "strikethrough": True,
        "tagline": "delvist leveret",
        "unavailable_reason": "udsolgt",
        "comment": "<text, 34 characters>",
        "sort": "<number>",
        "pickedBy": "<text, 20 characters>",
        "customerId": "<number>",
        "pickup_code": "<number>",
        "replacement": None,
        "discounts": [
            {
                "title": "<text, 8 characters>",
                "amount": 500,
                "cpOfferId": "<number>",
                "family": "multi",
            }
        ],
        "product": {"price": 1500, "units": 400, "unitsOfMeasure": "g"},
        "children": [{"quantity": 1, "amount": 1500, "product": {"price": 1500}}],
    }


def test_a_sample_says_neither_who_the_customer_is_nor_what_they_bought() -> None:
    shared = json.dumps(shareable(PERSONAL_LINE), ensure_ascii=False)

    for personal in ("Hanne", "naboen", "Medarbejder", "1234", "4321", "18364", "9988"):
        assert personal not in shared
    for bought in ("Æbleskiver", "Karen Volf", "example.invalid", "Andet"):
        assert bought not in shared


def test_a_voucher_sample_keeps_the_amount_and_drops_the_code() -> None:
    data = details("order_details_captured.json")
    data["stat"]["vouchers"] = [{"amount": 5000, "code": "JUL2026", "voucherId": 77}]

    [shape] = OrderDetails.from_dict(data).unconfirmed

    assert shape.sample["vouchers"] == [
        {"amount": 5000, "code": "<text, 7 characters>", "voucherId": "<number>"}
    ]


def test_numbers_too_large_to_be_an_amount_are_dropped() -> None:
    assert shareable({"amount": 999_999, "barcode": 5701234567890, "mobile": 12345678}) == {
        "amount": 999_999,
        "barcode": "<number>",
        "mobile": "<number>",
    }


def test_a_long_status_code_is_cut() -> None:
    history = copy.deepcopy(load_fixture("order_history.json")["orders"][0])
    history["status"] = "x" * 200

    [shape] = Order.from_dict(history).unconfirmed

    assert shape.sample == {"status": "x" * 40}
