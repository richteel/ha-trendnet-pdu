"""Async client for the local JSON API of TRENDnet networked PDUs (TPI-06).

This module only depends on aiohttp so it can be split out into a standalone
PyPI library later.

The API is the one the PDU's own web interface uses (served at /api):

* POST /api/sys/login                 {"userLogin": {"usr": ..., "pwd": ...}}
                                      -> {"token": ..., "timeout": 3600, "errCode": 0}
* GET  /api/dashboard/agent           system status, power totals, serial, MAC
* GET  /api/dashboard/switchview      per-outlet name/state/power/voltage/current
* PUT  /api/overview/outlet/enable    {"outletEnConfs": {"outlet_id": n, "outlet_enable": 0|1}}
* PUT  /api/overview/outlet/reboot    {"outletRBConfs": {"outlet_id": n}}  (99 = all)

Every call except login needs the header ``Authorization: bearer <token>``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import logging
import re
import time
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

OUTLET_COUNT = 6
ALL_OUTLETS = 99

PATH_LOGIN = "/api/sys/login"
PATH_DASHBOARD = "/api/dashboard/agent"
PATH_SWITCHVIEW = "/api/dashboard/switchview"
PATH_OUTLET_ENABLE = "/api/overview/outlet/enable"
PATH_OUTLET_REBOOT = "/api/overview/outlet/reboot"

# Log in again this many seconds before the token is due to expire.
TOKEN_REFRESH_MARGIN = 120
DEFAULT_TOKEN_LIFETIME = 3600

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


class TrendnetPduError(Exception):
    """Base error for the PDU client."""


class TrendnetPduConnectionError(TrendnetPduError):
    """The PDU could not be reached or returned something unexpected."""


class TrendnetPduAuthError(TrendnetPduError):
    """The PDU rejected the username or password."""


@dataclass(slots=True)
class Outlet:
    """State of one outlet."""

    number: int
    name: str | None = None
    enabled: bool | None = None
    """Relay switched on (the On/Off toggle in the web interface)."""
    powered: bool | None = None
    """Outlet is actually delivering power (lags `enabled` during power-on delay)."""
    power: float | None = None
    voltage: float | None = None
    current: float | None = None


@dataclass(slots=True)
class PduStatus:
    """A full snapshot of the PDU."""

    serial_number: str | None = None
    mac_address: str | None = None
    system_name: str | None = None
    firmware_version: str | None = None
    uptime: str | None = None
    voltage: float | None = None
    total_current: float | None = None
    frequency: float | None = None
    temperature: float | None = None
    temperature_unit: str | None = None
    """"C" or "F", or None if the PDU did not say."""
    total_power: float | None = None
    max_power: float | None = None
    available_power: float | None = None
    outlets: dict[int, Outlet] = field(default_factory=dict)


def parse_number(value: Any) -> float | None:
    """Turn values like ``"65.0"``, ``"110 "``, ``123`` or ``"93.4 °F"`` into floats."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = _NUMBER_RE.search(str(value))
    return float(match.group()) if match else None


def parse_bool(value: Any) -> bool | None:
    """Turn ``true``/``1``/``"1"``/``"true"``/``"on"`` style values into bools."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in ("1", "true", "on", "yes", "enable", "enabled"):
        return True
    if text in ("0", "false", "off", "no", "disable", "disabled"):
        return False
    return None


def parse_temperature_unit(value: Any) -> str | None:
    """Return "C" or "F" if the temperature string carries a unit.

    Firmware 1.1.0.27 sends the single-character symbols, e.g. " 94.8 ℉"
    (U+2109); older mock data used "°F".
    """
    if not isinstance(value, str):
        return None
    text = value.upper()
    if "℃" in text or "C" in text:
        return "C"
    if "℉" in text or "F" in text:
        return "F"
    return None


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_status(dashboard: dict[str, Any], switchview: dict[str, Any]) -> PduStatus:
    """Build a PduStatus from the dashboard and switchview responses."""
    switch_info = dashboard.get("dashSwitchInfo") or {}
    system = dashboard.get("dashSystemStatus") or {}
    admin = dashboard.get("dashAdminInfo") or {}
    ether = dashboard.get("dashEtherInfo") or {}
    power = dashboard.get("dashPowerConsumption") or {}
    outlets_raw = switchview.get("switchOutletStatus") or {}

    status = PduStatus(
        serial_number=_str_or_none(admin.get("serial_no")),
        mac_address=_str_or_none(ether.get("mac_addr")),
        system_name=_str_or_none(admin.get("system_name")),
        firmware_version=_str_or_none(switch_info.get("fw_version")),
        uptime=_str_or_none(switch_info.get("uptime")),
        voltage=parse_number(system.get("voltage")),
        total_current=parse_number(system.get("total_current")),
        frequency=parse_number(system.get("frequency")),
        temperature=parse_number(system.get("temperature")),
        temperature_unit=parse_temperature_unit(system.get("temperature")),
        total_power=parse_number(power.get("total_used_watts")),
        max_power=parse_number(power.get("total_max_watts")),
        available_power=parse_number(power.get("total_available_watts")),
    )

    for number in range(1, OUTLET_COUNT + 1):
        prefix = f"outlet{number}_"
        outlet_power = parse_number(outlets_raw.get(f"{prefix}power"))
        if outlet_power is None:
            # The dashboard reports the same value under a different key.
            outlet_power = parse_number(power.get(f"out{number}_watts"))
        status.outlets[number] = Outlet(
            number=number,
            name=_str_or_none(outlets_raw.get(f"{prefix}name")),
            enabled=parse_bool(outlets_raw.get(f"{prefix}enable")),
            powered=parse_bool(outlets_raw.get(f"{prefix}status")),
            power=outlet_power,
            voltage=parse_number(outlets_raw.get(f"{prefix}voltage")),
            current=parse_number(outlets_raw.get(f"{prefix}current")),
        )
    return status


class TrendnetPdu:
    """Client for one PDU."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        *,
        port: int = 80,
        request_timeout: float = 10.0,
    ) -> None:
        """Create the client. ``session`` is owned by the caller."""
        self._session = session
        self._host = host.strip().removeprefix("http://").rstrip("/")
        self._port = port
        self._username = username
        self._password = password
        self._timeout = aiohttp.ClientTimeout(total=request_timeout)
        self._token: str | None = None
        self._token_expires = 0.0
        # The PDU is a small embedded device: never talk to it in parallel.
        self._lock = asyncio.Lock()

    @property
    def host(self) -> str:
        """Host name or IP address of the PDU."""
        return self._host

    @property
    def base_url(self) -> str:
        """Base URL of the PDU's web interface."""
        if self._port == 80:
            return f"http://{self._host}"
        return f"http://{self._host}:{self._port}"

    async def login(self) -> None:
        """Log in and store a fresh token."""
        async with self._lock:
            await self._login()

    async def get_status(self) -> PduStatus:
        """Read everything the integration needs."""
        async with self._lock:
            dashboard = await self._call("get", PATH_DASHBOARD)
            switchview = await self._call("get", PATH_SWITCHVIEW)
        return parse_status(dashboard, switchview)

    async def set_outlet(self, outlet: int, on: bool) -> None:
        """Switch an outlet's relay on or off."""
        _check_outlet(outlet)
        payload = {"outletEnConfs": {"outlet_id": outlet, "outlet_enable": int(on)}}
        async with self._lock:
            await self._call("put", PATH_OUTLET_ENABLE, payload)

    async def reboot_outlet(self, outlet: int) -> None:
        """Power-cycle one outlet, or all of them with ``ALL_OUTLETS``."""
        if outlet != ALL_OUTLETS:
            _check_outlet(outlet)
        payload = {"outletRBConfs": {"outlet_id": outlet}}
        async with self._lock:
            await self._call("put", PATH_OUTLET_REBOOT, payload)

    # Internal helpers. Callers must hold self._lock.

    async def _login(self) -> None:
        payload = {"userLogin": {"usr": self._username, "pwd": self._password}}
        status, data = await self._raw_request("post", PATH_LOGIN, payload, token="")
        if status in (401, 403):
            raise TrendnetPduAuthError("Login rejected by the PDU")
        if status != 200 or not isinstance(data, dict):
            raise TrendnetPduConnectionError(f"Unexpected login response (HTTP {status})")
        token = data.get("token")
        if data.get("errCode", 0) != 0 or not token:
            raise TrendnetPduAuthError(
                f"Login rejected by the PDU: {data.get('message') or data.get('errCode')}"
            )
        lifetime = parse_number(data.get("timeout")) or DEFAULT_TOKEN_LIFETIME
        self._token = str(token)
        self._token_expires = time.monotonic() + max(lifetime - TOKEN_REFRESH_MARGIN, 30)
        _LOGGER.debug("Logged in to %s, token valid for %ss", self._host, lifetime)

    async def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Make an authenticated call, logging in again once if needed."""
        if self._token is None or time.monotonic() >= self._token_expires:
            await self._login()

        for attempt in (1, 2):
            status, data = await self._raw_request(method, path, payload, token=self._token)
            if status == 200 and isinstance(data, dict) and data.get("errCode", 0) == 0:
                return data
            if attempt == 1 and (status in (401, 403) or status == 200):
                # Token expired or was invalidated (for example the PDU rebooted).
                _LOGGER.debug("Call to %s failed (HTTP %s, %s); logging in again", path, status, data)
                self._token = None
                await self._login()
                continue
            break

        if status in (401, 403):
            raise TrendnetPduAuthError(f"PDU refused {path} after logging in again")
        message = data.get("message") if isinstance(data, dict) else None
        raise TrendnetPduConnectionError(
            f"PDU call {method.upper()} {path} failed (HTTP {status}): {message or data!r}"
        )

    async def _raw_request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None,
        *,
        token: str | None,
    ) -> tuple[int, Any]:
        # Mirror the web interface's fetch() call: JSON body sent as text, and
        # a lower-case "bearer" scheme.
        headers = {"Authorization": f"bearer {token or ''}"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "text/plain;charset=UTF-8"
            data = json.dumps(payload)
        url = self.base_url + path
        try:
            async with self._session.request(
                method.upper(), url, headers=headers, data=data, timeout=self._timeout
            ) as resp:
                text = await resp.text()
                status = resp.status
        except (aiohttp.ClientError, TimeoutError) as err:
            raise TrendnetPduConnectionError(f"Cannot reach PDU at {url}: {err}") from err

        if not text:
            return status, None
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text


def _check_outlet(outlet: int) -> None:
    if not 1 <= outlet <= OUTLET_COUNT:
        raise ValueError(f"Outlet must be 1-{OUTLET_COUNT}, got {outlet}")
