"""Tests for the repair issue raised when Bilka keeps answering unexpectedly."""

from datetime import timedelta

import httpx2
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.bilkatogo.const import DOMAIN
from tests.fake_bilka import FakeBilka, Scripted
from tests.ha.conftest import SetupIntegration

# Polls are an hour apart while Bilka fails, so the 25th failure is a day after the first.
A_DAY_OF_UPDATES = 25


def not_understood() -> httpx2.Response:
    """Return an answer the library does not understand."""
    return httpx2.Response(200, text="<html>new website</html>")


async def failed_updates(
    hass: HomeAssistant,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
    count: int,
    failure: Scripted | None = None,
) -> None:
    """Run `count` hourly updates that Bilka answers with `failure`."""
    for _ in range(count):
        bilka.script("order_history", failure or not_understood())
        freezer.tick(timedelta(minutes=60))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def issue(hass: HomeAssistant, entry: MockConfigEntry) -> ir.IssueEntry | None:
    """Return the entry's repair issue, if raised."""
    return ir.async_get(hass).async_get_issue(DOMAIN, f"bilka_changed_{entry.entry_id}")


async def test_a_day_of_unexpected_answers_raises_a_repair_issue(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test the issue is raised after a day of unexpected answers, not before."""
    entry = await setup_integration()

    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES - 1)
    assert issue(hass, entry) is None

    await failed_updates(hass, bilka, freezer, 1)

    raised = issue(hass, entry)
    assert raised is not None
    assert raised.translation_key == "bilka_changed"
    assert raised.severity is ir.IssueSeverity.ERROR
    assert raised.is_fixable is False
    assert raised.translation_placeholders is not None
    assert raised.translation_placeholders["account"] == entry.title
    assert "OrderHistory" in raised.translation_placeholders["error"]


async def test_the_repair_issue_goes_away_when_an_update_succeeds(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a successful update withdraws the issue and starts the day over."""
    entry = await setup_integration()
    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES)
    assert issue(hass, entry) is not None

    freezer.tick(timedelta(minutes=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert issue(hass, entry) is None

    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES - 1)
    assert issue(hass, entry) is None


async def test_an_unreachable_bilka_raises_no_repair_issue(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a day without reaching Bilka raises nothing: no update fixes that."""
    entry = await setup_integration()

    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES, httpx2.ConnectError("down"))

    assert issue(hass, entry) is None


async def test_an_unreachable_bilka_in_between_starts_the_day_over(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test the unexpected answers must come update after update for a day."""
    entry = await setup_integration()
    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES - 1)
    await failed_updates(hass, bilka, freezer, 1, httpx2.ConnectError("down"))

    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES - 1)
    assert issue(hass, entry) is None

    await failed_updates(hass, bilka, freezer, 1)
    assert issue(hass, entry) is not None


async def test_removing_the_account_removes_its_repair_issue(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    bilka: FakeBilka,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test the issue does not outlive the config entry."""
    entry = await setup_integration()
    await failed_updates(hass, bilka, freezer, A_DAY_OF_UPDATES)
    assert issue(hass, entry) is not None

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert issue(hass, entry) is None
