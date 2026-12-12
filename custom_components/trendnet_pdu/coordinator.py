"""Polling coordinator for the TRENDnet PDU integration."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PduStatus, TrendnetPdu, TrendnetPduAuthError, TrendnetPduError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type TrendnetPduConfigEntry = ConfigEntry[TrendnetPduCoordinator]


class TrendnetPduCoordinator(DataUpdateCoordinator[PduStatus]):
    """Fetches the PDU's state on a timer."""

    config_entry: TrendnetPduConfigEntry

    def __init__(self, hass: HomeAssistant, entry: TrendnetPduConfigEntry, client: TrendnetPdu) -> None:
        """Set up the coordinator."""
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self.client = client

    async def _async_update_data(self) -> PduStatus:
        try:
            return await self.client.get_status()
        except TrendnetPduAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TrendnetPduError as err:
            raise UpdateFailed(str(err)) from err
