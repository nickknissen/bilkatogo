"""Constants for the BilkaToGo integration."""

from datetime import timedelta
from logging import getLogger

from homeassistant.const import Platform

LOGGER = getLogger(__package__)

DOMAIN = "bilkatogo"
PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]
CURRENCY = "DKK"
WEBSITE_URL = "https://www.bilkatogo.dk"
ISSUES_URL = "https://github.com/nickknissen/bilkatogo/issues"

UPDATE_INTERVAL = timedelta(minutes=60)
FAST_UPDATE_INTERVAL = timedelta(minutes=5)
FAST_UPDATE_LEAD_TIME = timedelta(hours=3)
# How long Bilka's answers must have been unexpected, update after update, before a repair
# issue says so. Shorter spells are usually Bilka's maintenance page.
UNEXPECTED_ANSWERS_BEFORE_ISSUE = timedelta(hours=24)
