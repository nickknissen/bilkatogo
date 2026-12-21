"""Keep what Bilka sent in an unconfirmed shape, and ask the user to report it."""

from collections.abc import Iterable
from typing import Any

from bilkatogo import UnconfirmedShape

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN, ISSUES_URL

STORAGE_VERSION = 1


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.unconfirmed")


def _issue_id(entry_id: str) -> str:
    return f"unconfirmed_shape_{entry_id}"


class UnconfirmedShapes:
    """The first sample of each kind of unconfirmed shape Bilka sent for one account.

    The Order a shape came with is gone from the integration's data once the next Order is
    placed, so its sample is kept for the diagnostics, where a report can carry it. A sample
    leaves out who the customer is and what they bought (ADR 0010); the library builds it.
    One of each kind is enough to confirm a shape, and bounds what is kept.

    What an older version of the integration kept is dropped: the version in use may
    already read the shape, and reports it again if not.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Keep the samples in the entry's own store."""
        self._hass = hass
        self._entry = entry
        self._store = _store(hass, entry.entry_id)
        self._version = ""
        self._shapes: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        """Load what this version of the integration kept before the last restart."""
        integration = await async_get_integration(self._hass, DOMAIN)
        self._version = str(integration.version)
        data = await self._store.async_load() or {}
        if data.get("integration_version") == self._version:
            self._shapes = data.get("shapes", {})
        self._async_update_issue()

    async def async_record(self, shapes: Iterable[UnconfirmedShape]) -> None:
        """Keep the first sample of each kind not kept yet."""
        new = False
        for shape in shapes:
            if shape.kind.value in self._shapes:
                continue
            self._shapes[shape.kind.value] = {
                "first_seen": dt_util.utcnow().isoformat(),
                "sample": shape.sample,
            }
            new = True
        if not new:
            return
        await self._store.async_save(self.as_dict())
        self._async_update_issue()

    def as_dict(self) -> dict[str, Any]:
        """Return what is kept, as it is stored and as the diagnostics show it."""
        return {"integration_version": self._version, "shapes": self._shapes}

    @callback
    def _async_update_issue(self) -> None:
        if not self._shapes:
            ir.async_delete_issue(self._hass, DOMAIN, _issue_id(self._entry.entry_id))
            return
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            _issue_id(self._entry.entry_id),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            learn_more_url=ISSUES_URL,
            translation_key="unconfirmed_shape",
            translation_placeholders={
                "account": self._entry.title,
                "kinds": ", ".join(sorted(self._shapes)),
            },
        )


async def async_remove_unconfirmed(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the entry's samples and its repair issue."""
    await _store(hass, entry_id).async_remove()
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry_id))
