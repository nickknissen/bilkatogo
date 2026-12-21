"""Tests for keeping and reporting what Bilka sent in an unconfirmed shape."""

import json
from datetime import timedelta
from typing import Any, cast

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.bilkatogo.const import DOMAIN
from tests.fake_bilka import FakeBilka
from tests.ha.conftest import SetupIntegration

# The Order whose two Missing Items are in the inferred shape (#27).
ORDER_NUMBER = "900000000003"


def pack_order_with_missing_items(bilka: FakeBilka) -> None:
    """Make the Order with Missing Items the only one, and Packed."""
    bilka.orders = [{**bilka.orders[0], "orderId": ORDER_NUMBER, "status": "Pakket"}]
    details = bilka.details[ORDER_NUMBER]
    bilka.details[ORDER_NUMBER] = {"order": {**details["order"], "status": "Pakket"}}


def issue(hass: HomeAssistant, entry: MockConfigEntry) -> ir.IssueEntry | None:
    """Return the entry's repair issue, if raised."""
    return ir.async_get(hass).async_get_issue(DOMAIN, f"unconfirmed_shape_{entry.entry_id}")


def stored(hass_storage: dict[str, Any], entry: MockConfigEntry) -> dict[str, Any]:
    """Return what the entry's store of samples holds."""
    return cast("dict[str, Any]", hass_storage[f"{DOMAIN}.{entry.entry_id}.unconfirmed"]["data"])


async def next_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Move time on to the next scheduled update and wait for it to finish."""
    freezer.tick(timedelta(minutes=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_an_order_in_confirmed_shapes_raises_nothing(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
) -> None:
    """Test nothing is kept or raised for an Order Bilka sent in captured shapes."""
    entry = await setup_integration()

    assert issue(hass, entry) is None
    assert f"{DOMAIN}.{entry.entry_id}.unconfirmed" not in hass_storage


async def test_an_unconfirmed_shape_raises_a_repair_issue_and_keeps_a_sample(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test a Missing Item in the inferred shape is reported once, with a sample."""
    pack_order_with_missing_items(bilka)

    entry = await setup_integration()

    raised = issue(hass, entry)
    assert raised is not None
    assert raised.translation_key == "unconfirmed_shape"
    assert raised.severity is ir.IssueSeverity.WARNING
    assert raised.is_fixable is False
    assert raised.translation_placeholders == {
        "account": entry.title,
        "kinds": "missing_item",
    }
    shapes = stored(hass_storage, entry)["shapes"]
    assert list(shapes) == ["missing_item"]
    assert shapes["missing_item"]["sample"]["unavailable_quantity"] == 2
    assert shapes["missing_item"]["sample"]["unavailable_reason"] == "Udsolgt"


async def test_a_sample_says_neither_who_the_customer_is_nor_what_they_bought(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test what is kept holds no Product, Order Number or account."""
    pack_order_with_missing_items(bilka)

    entry = await setup_integration()

    kept = json.dumps(stored(hass_storage, entry), ensure_ascii=False)
    for personal in ("Skyr", "Havregryn", "932058", ORDER_NUMBER, entry.title):
        assert personal not in kept


async def test_the_sample_outlives_its_order_in_the_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test the diagnostics still carry the sample once a newer Order is the current one."""
    plain_orders = bilka.orders
    pack_order_with_missing_items(bilka)
    entry = await setup_integration()
    bilka.orders = plain_orders

    # Not by moving time on: that outdates the access token `hass_client` signs in with.
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    data = cast("dict[str, Any]", diagnostics["data"])
    assert data["details"] is None
    unconfirmed = cast("dict[str, Any]", diagnostics["unconfirmed"])
    assert unconfirmed["shapes"]["missing_item"]["sample"]["unavailable_quantity"] == 2
    assert issue(hass, entry) is not None


async def test_an_unknown_order_status_is_reported(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test a Bilka Status Code the library does not know is kept as a sample."""
    bilka.orders = [{**bilka.orders[0], "status": "Delvist pakket"}]

    entry = await setup_integration()

    assert issue(hass, entry) is not None
    assert stored(hass_storage, entry)["shapes"]["order_status"]["sample"] == {
        "status": "Delvist pakket"
    }


async def test_only_the_first_sample_of_a_kind_is_kept(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test later updates with the same kind of shape change nothing."""
    pack_order_with_missing_items(bilka)
    entry = await setup_integration()
    first = json.dumps(stored(hass_storage, entry))

    await next_update(hass, freezer)

    assert json.dumps(stored(hass_storage, entry)) == first


async def test_the_repair_issue_comes_back_after_a_restart(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test a reload raises the issue again from what is kept, without a new sample."""
    pack_order_with_missing_items(bilka)
    entry = await setup_integration()
    await hass.config_entries.async_unload(entry.entry_id)
    ir.async_delete_issue(hass, DOMAIN, f"unconfirmed_shape_{entry.entry_id}")
    bilka.orders = [{**bilka.orders[0], "status": "Bestilt"}]

    await setup_integration()

    assert issue(hass, entry) is not None


async def test_samples_kept_by_another_version_are_dropped(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    config_entry: MockConfigEntry,
    setup_integration: SetupIntegration,
) -> None:
    """Test an update of the integration starts over: it may read the shape now."""
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}.unconfirmed"] = {
        "version": 1,
        "key": f"{DOMAIN}.{config_entry.entry_id}.unconfirmed",
        "data": {
            "integration_version": "0.0.1",
            "shapes": {"missing_item": {"first_seen": "2026-01-01T00:00:00+00:00"}},
        },
    }

    entry = await setup_integration()

    assert issue(hass, entry) is None


async def test_removing_the_account_removes_the_samples_and_the_repair_issue(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
) -> None:
    """Test neither outlives the config entry."""
    pack_order_with_missing_items(bilka)
    entry = await setup_integration()
    assert issue(hass, entry) is not None

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert issue(hass, entry) is None
    assert f"{DOMAIN}.{entry.entry_id}.unconfirmed" not in hass_storage
