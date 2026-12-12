"""Constants for the TRENDnet PDU integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "trendnet_pdu"
MANUFACTURER: Final = "TRENDnet"
DEFAULT_MODEL: Final = "TPI-06"
DEFAULT_NAME: Final = "TPI-06"
DEFAULT_USERNAME: Final = "admin"

CONF_SCAN_INTERVAL: Final = "scan_interval"
DEFAULT_SCAN_INTERVAL: Final = 15  # seconds
MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 300

# The PDU applies its per-outlet power on/off delay (1-60 s) before the relay
# changes, so refresh again a little after a command.
COMMAND_REFRESH_DELAY: Final = timedelta(seconds=3)
