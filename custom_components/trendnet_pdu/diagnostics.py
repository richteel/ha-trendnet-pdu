"""Diagnostics download for the TRENDnet PDU integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import TrendnetPduConfigEntry

TO_REDACT = {CONF_HOST, CONF_PASSWORD, CONF_USERNAME, "serial_number", "mac_address"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TrendnetPduConfigEntry
) -> dict[str, Any]:
    """Return redacted config and the last snapshot from the PDU."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "status": async_redact_data(asdict(coordinator.data), TO_REDACT) if coordinator.data else None,
    }
