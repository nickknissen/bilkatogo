from decimal import Decimal

import pytest

from bilkatogo import BilkaToGoClient, OrderDetails
from tests.fake_bilka import EMAIL, PASSWORD, FakeBilka

CAPTURED = "900000000004"


async def fetch(bilka: FakeBilka, order_number: str) -> OrderDetails:
    async with (
        bilka.client() as http,
        BilkaToGoClient(EMAIL, PASSWORD, http_client=http) as client,
    ):
        return await client.get_order(order_number)


@pytest.mark.asyncio
async def test_captured_order_total_and_breakdown_in_kroner(bilka: FakeBilka) -> None:
    details = await fetch(bilka, CAPTURED)

    assert str(details.order_total) == "793.80"
    assert str(details.service_fee) == "39.00"
    assert str(details.deposit) == "1.50"
    assert details.packaging == Decimal("0.00")
    assert details.delivery_fee == Decimal("0.00")
    assert details.discount == Decimal("0.00")


@pytest.mark.asyncio
async def test_discount_adds_offers_membership_personal_offers_and_vouchers(
    bilka: FakeBilka,
) -> None:
    bilka.details[CAPTURED]["order"]["stat"].update(
        {
            "promo": 1000,
            "membership_offer_discount": 250,
            "personalized_offer_discount": 125,
            "vouchers": [{"amount": 5000}, {"amount": 2000}],
            "packaging_price": 400,
            "delivery_price": 4900,
        }
    )

    details = await fetch(bilka, CAPTURED)

    assert str(details.discount) == "83.75"
    assert str(details.packaging) == "4.00"
    assert str(details.delivery_fee) == "49.00"


@pytest.mark.asyncio
async def test_order_without_a_stat_has_a_zero_breakdown(bilka: FakeBilka) -> None:
    del bilka.details[CAPTURED]["order"]["stat"]

    details = await fetch(bilka, CAPTURED)

    assert str(details.order_total) == "793.80"
    assert (details.deposit, details.service_fee, details.discount) == (0, 0, 0)


@pytest.mark.asyncio
async def test_captured_packing_change_adds_up_substitutions_and_the_sold_out_line(
    bilka: FakeBilka,
) -> None:
    # Captured 2026-12-20: Julemedister replaced by one 11.00 cheaper, Gløgg by one at the
    # same line total, and 45.00 of Æbleskiver not packed. 1371.65 is also what Bilka had
    # reserved on the card (`payments`, trimmed from the fixture).
    details = await fetch(bilka, "900000000006")

    assert str(details.order_total) == "1315.65"
    assert str(details.packing_change) == "-56.00"
    assert str(details.ordered_total) == "1371.65"


@pytest.mark.asyncio
async def test_captured_discount_from_offers_is_what_was_saved(bilka: FakeBilka) -> None:
    # Captured 2026-12-20, an Order with Offers: Bilka's `stat.promo` is 53550, a positive
    # number of øre, and bilkatogo.dk shows the Order with "Sparet i alt -535,50". Bilka's
    # `price_no_promo` is the page's "varer før besparelser": products only, without the
    # Service Fee, Deposit and paper bag, so it is not the Order Total plus the Discount.
    # No capture has a personal offer or a voucher yet (#28).
    details = await fetch(bilka, "900000000006")

    assert str(details.discount) == "535.50"


@pytest.mark.asyncio
async def test_captured_discount_adds_the_membership_discount_to_offers(
    bilka: FakeBilka,
) -> None:
    # Captured 2026-11-03: `promo` 2955 and `membership_offer_discount` 1500, both positive.
    # Bilka takes both off: products before savings 860.53, less 44.55, plus the Service
    # Fee 39.00 and Packaging 5.00, is the Order Total.
    details = await fetch(bilka, "900000000005")

    assert str(details.discount) == "44.55"
    assert details.order_total == (
        Decimal("860.53") - details.discount + details.service_fee + details.packaging
    )


@pytest.mark.asyncio
async def test_ordered_total_is_not_bilkas_ordered_price(bilka: FakeBilka) -> None:
    # The order history says 512.00 for this Order. Its lines say packing added 8.50:
    # Minimælk for 19.50 instead of Letmælk for 11.00.
    details = await fetch(bilka, "900000000001")

    assert str(details.order_total) == "509.00"
    assert str(details.packing_change) == "8.50"
    assert str(details.ordered_total) == "500.50"


@pytest.mark.asyncio
async def test_order_packed_as_ordered_has_no_packing_change(bilka: FakeBilka) -> None:
    details = await fetch(bilka, CAPTURED)

    assert details.packing_change == Decimal("0.00")
    assert details.ordered_total == details.order_total


@pytest.mark.asyncio
async def test_missing_item_of_the_inferred_shape_is_left_out_of_the_packing_change(
    bilka: FakeBilka,
) -> None:
    # Skyr and Havregryn have the inferred shape (#27), so only the Substitution counts.
    details = await fetch(bilka, "900000000003")

    assert [item.product for item in details.missing_items] == ["Skyr", "Havregryn"]
    assert str(details.packing_change) == "8.50"


@pytest.mark.asyncio
async def test_get_order_by_number_does_not_read_the_history(bilka: FakeBilka) -> None:
    details = await fetch(bilka, "900000000001")

    assert details.order_number == "900000000001"
    assert bilka.calls("order_history") == []


@pytest.mark.asyncio
async def test_current_order_reads_the_history_once(bilka: FakeBilka) -> None:
    async with (
        bilka.client() as http,
        BilkaToGoClient(EMAIL, PASSWORD, http_client=http) as client,
    ):
        details = await client.get_current_order()

    assert details is not None
    assert str(details.ordered_total) == "456.00"
    assert len(bilka.calls("order_history")) == 1
