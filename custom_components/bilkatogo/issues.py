"""The repair issue for a Bilka that keeps answering unexpectedly."""

from datetime import datetime

from bilkatogo import BilkaToGoError, UnexpectedResponseError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, ISSUES_URL, UNEXPECTED_ANSWERS_BEFORE_ISSUE

# When each entry's unbroken run of unexpected answers began, by entry ID. Kept outside the
# coordinator, which is made anew each time Home Assistant retries a failed setup.
UNEXPECTED_SINCE: HassKey[dict[str, datetime]] = HassKey(f"{DOMAIN}_unexpected_since")


def _issue_id(entry: ConfigEntry) -> str:
    return f"bilka_changed_{entry.entry_id}"


@callback
def async_update_succeeded(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget the unexpected answers and withdraw the repair issue.

    Also called when the entry is removed.
    """
    hass.data.setdefault(UNEXPECTED_SINCE, {}).pop(entry.entry_id, None)
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))


@callback
def async_update_failed(
    hass: HomeAssistant, entry: ConfigEntry, err: BilkaToGoError
) -> None:
    """Raise the repair issue once Bilka's answers have been unexpected for a day.

    A Bilka that is busy or unreachable in between starts the day over: that passes by
    itself, and no update of the integration helps.
    """
    since = hass.data.setdefault(UNEXPECTED_SINCE, {})
    if not isinstance(err, UnexpectedResponseError):
        since.pop(entry.entry_id, None)
        return
    began = since.setdefault(entry.entry_id, dt_util.utcnow())
    if dt_util.utcnow() - began < UNEXPECTED_ANSWERS_BEFORE_ISSUE:
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        _issue_id(entry),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        learn_more_url=ISSUES_URL,
        translation_key="bilka_changed",
        translation_placeholders={"account": entry.title, "error": str(err)},
    )
