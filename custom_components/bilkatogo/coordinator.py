"""Poll Bilka for the Current Order, its details and the Pickup Slots."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from bilkatogo import (
    BilkaToGoClient,
    BilkaToGoError,
    InvalidCredentialsError,
    Order,
    OrderDetails,
    OrderStatus,
    PickupSlots,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .announcer import announcers
from .const import (
    DOMAIN,
    FAST_UPDATE_INTERVAL,
    FAST_UPDATE_LEAD_TIME,
    LOGGER,
    UPDATE_INTERVAL,
)
from .issues import async_update_failed, async_update_succeeded
from .unconfirmed import UnconfirmedShapes

DETAILS_STATUSES = frozenset(
    {
        OrderStatus.PACKED,
        OrderStatus.NOT_COLLECTED,
        OrderStatus.CANCELLED,
        OrderStatus.SOLD_OUT,
    }
)

type BilkaToGoConfigEntry = ConfigEntry[BilkaToGoCoordinator]


def polling_interval(order: Order | None, now: datetime) -> timedelta:
    """Return the wait before the next poll: shorter close to the Order's Pickup Slot."""
    if order is None or order.pickup_slot is None or order.finished:
        return UPDATE_INTERVAL
    # Subtract `now` first: a Copenhagen time minus a timedelta is wall-clock arithmetic,
    # which is an hour off across a change to or from summer time.
    until_fast = order.pickup_slot.starts_at - now - FAST_UPDATE_LEAD_TIME
    if until_fast <= timedelta(0):
        return FAST_UPDATE_INTERVAL
    return min(UPDATE_INTERVAL, until_fast)


def backoff_interval(interval: timedelta, failures: int) -> timedelta:
    """Return the wait before the next poll after `failures` failed updates in a row.

    That is `interval` doubled per failure, never more than the normal interval.
    """
    # Doubles one failure at a time: 2**failures would overflow a timedelta in a long outage.
    for _ in range(failures):
        interval *= 2
        if interval >= UPDATE_INTERVAL:
            return UPDATE_INTERVAL
    return interval


@dataclass
class BilkaToGoData:
    """What one update fetched from Bilka."""

    order: Order | None
    details: OrderDetails | None = None
    orders: list[Order] = field(default_factory=list)
    # None when Bilka failed to answer for them this update.
    pickup_slots: PickupSlots | None = None
    # What this update announced for the first time, by event type.
    announced: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


class BilkaToGoCoordinator(DataUpdateCoordinator[BilkaToGoData]):
    """Poll one account, faster as its Current Order's Pickup Slot nears."""

    config_entry: BilkaToGoConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: BilkaToGoConfigEntry, client: BilkaToGoClient
    ) -> None:
        """Poll the account through `client`."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.announcers = announcers(hass, entry.entry_id)
        self.unconfirmed = UnconfirmedShapes(hass, entry)
        # Back off polling while Bilka fails (backoff_interval).
        self.consecutive_failures = 0

    async def _async_setup(self) -> None:
        for announcer in self.announcers:
            await announcer.async_load()
        await self.unconfirmed.async_load()

    async def _async_update_data(self) -> BilkaToGoData:
        try:
            history = await self.client.get_order_history()
            order = history.current_order
            details = await self._async_fetch_details(order)
        except InvalidCredentialsError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="auth_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except BilkaToGoError as err:
            self.consecutive_failures += 1
            async_update_failed(self.hass, self.config_entry, err)
            # update_interval stays what the last success set; retry_after only delays the
            # next refresh.
            retry_after = backoff_interval(
                self.update_interval or UPDATE_INTERVAL, self.consecutive_failures
            )
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
                retry_after=retry_after.total_seconds(),
            ) from err
        self.consecutive_failures = 0
        async_update_succeeded(self.hass, self.config_entry)
        await self.unconfirmed.async_record(
            [
                *(order.unconfirmed if order else []),
                *(details.unconfirmed if details else []),
            ]
        )
        pickup_slots = await self._async_fetch_pickup_slots()
        self.update_interval = polling_interval(order, dt_util.utcnow())
        announced = {}
        if details:
            for announcer in self.announcers:
                announced[announcer.event_type] = await announcer.async_announce(
                    details
                )
        return BilkaToGoData(
            order=order,
            details=details,
            orders=history.orders,
            pickup_slots=pickup_slots,
            announced=announced,
        )

    async def _async_fetch_pickup_slots(self) -> PickupSlots | None:
        """Fetch the coming Pickup Slots for the Cart.

        Returns None when Bilka fails to answer for them, so that this never fails the
        update of the Order.
        """
        try:
            return await self.client.get_pickup_slots()
        except BilkaToGoError as err:
            LOGGER.debug("Could not fetch pickup slots: %s", err)
            return None

    async def _async_fetch_details(self, order: Order | None) -> OrderDetails | None:
        """Fetch Order Details once the Current Order is Packed or later.

        Before Packed there is nothing to show yet. A Picked Up Order no longer changes, so
        its details are fetched only if none are kept for it yet (after a restart, or when
        Packed fell between two polls) and then kept.
        """
        if order is None:
            return None
        previous = self.data.details if self.data else None
        if order.status is OrderStatus.PICKED_UP:
            if previous and previous.order_number == order.order_number:
                return previous
            return await self.client.get_order(order)
        if order.status in DETAILS_STATUSES:
            return await self.client.get_order(order)
        return None
