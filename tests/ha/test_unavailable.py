"""Tests for entities while Bilka is unavailable."""

from datetime import timedelta

import httpx2
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from bilkatogo import REQUEST_TIMEOUT_SECONDS
from custom_components.bilkatogo.const import DOMAIN
from tests.fake_bilka import LOGGED_OUT, FakeBilka, Scripted
from tests.ha.conftest import SetupIntegration

FAILURES: dict[str, Scripted] = {
    "unreachable": httpx2.ConnectError("down"),
    "timeout": httpx2.ReadTimeout("slow"),
    "server_error": httpx2.Response(500, text="oops"),
    "not_json": httpx2.Response(200, text="<html>maintenance</html>"),
}


async def next_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Move time on to the next scheduled update and wait for it to finish."""
    freezer.tick(timedelta(minutes=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def order_status(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Return the state of the Order Status sensor."""
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.unique_id}_order_status"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state.state


async def test_requests_wait_for_a_slow_bilka(
    setup_integration: SetupIntegration, bilka: FakeBilka
) -> None:
    """Test every request to Bilka uses the library's read timeout."""
    await setup_integration()

    assert bilka.requests
    for request in bilka.requests:
        assert request.extensions["timeout"]["read"] == REQUEST_TIMEOUT_SECONDS


@pytest.mark.parametrize("failure", FAILURES.values(), ids=FAILURES.keys())
async def test_failed_update_makes_entities_unavailable_without_reauth(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
    failure: Scripted,
) -> None:
    """Test a failed update makes the entities unavailable without starting reauth."""
    entry = await setup_integration()
    bilka.script("order_history", failure)

    await next_update(hass, freezer)

    assert order_status(hass, entry) == STATE_UNAVAILABLE
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_busy_login_service_makes_entities_unavailable_without_reauth(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a rate-limited login makes the entities unavailable without starting reauth."""
    entry = await setup_integration()
    bilka.script("order_history", LOGGED_OUT)
    bilka.script(
        "gigya_login",
        httpx2.Response(403, json={"errorCode": 403048, "errorMessage": "Too many requests"}),
    )

    await next_update(hass, freezer)

    assert len(bilka.calls("gigya_login")) == 2
    assert order_status(hass, entry) == STATE_UNAVAILABLE
    assert entry.state is ConfigEntryState.LOADED
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_entities_recover_on_the_next_successful_update(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test unavailable entities come back after the next successful update."""
    entry = await setup_integration()
    bilka.script("order_history", httpx2.ConnectError("down"))
    await next_update(hass, freezer)
    assert order_status(hass, entry) == STATE_UNAVAILABLE

    await next_update(hass, freezer)

    assert order_status(hass, entry) == "received"
