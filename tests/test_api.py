"""Tests for the PDU API client against a fake PDU."""

from __future__ import annotations

import aiohttp
import pytest

from trendnet_pdu_api import (
    ALL_OUTLETS,
    TrendnetPdu,
    TrendnetPduAuthError,
    TrendnetPduConnectionError,
    parse_bool,
    parse_number,
    parse_temperature_unit,
)

from .fake_pdu import PASSWORD, USERNAME, FakePdu


@pytest.fixture
async def pdu(aiohttp_server):
    fake = FakePdu()
    server = await aiohttp_server(fake.app())
    async with aiohttp.ClientSession() as session:
        client = TrendnetPdu(session, server.host, USERNAME, PASSWORD, port=server.port)
        yield fake, client


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("65.0", 65.0),
        ("110 ", 110.0),
        (123, 123.0),
        ("93.4 °F", 93.4),
        ("", None),
        (None, None),
        (True, None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (True, True),
        (False, False),
        (1, True),
        (0, False),
        ("1", True),
        ("false", False),
        ("?", None),
        (None, None),
    ],
)
def test_parse_bool(raw, expected):
    assert parse_bool(raw) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" 94.8 ℉", "F"),
        (" 34.1 ℃", "C"),
        ("93.4 °F", "F"),
        ("34.1 °C", "C"),
        ("34.1", None),
        (34.1, None),
    ],
)
def test_parse_temperature_unit(raw, expected):
    assert parse_temperature_unit(raw) == expected


async def test_status(pdu):
    fake, client = pdu
    status = await client.get_status()

    assert status.serial_number == "TESTSERIAL01"
    assert status.mac_address == "AA:BB:CC:DD:EE:FF"
    assert status.firmware_version == "1.1.0.27"
    assert status.voltage == 110.0
    assert status.total_current == 2.1
    assert status.frequency == 60.0
    assert status.temperature == 94.8
    assert status.temperature_unit == "F"
    assert status.total_power == 138.8
    assert status.max_power == 1440.0
    assert status.available_power == 1301.2

    assert [o.name for o in status.outlets.values()] == [
        "Genesis",
        "Exodus",
        "Atlas",
        "Mercury",
        "pxe01",
        "KVM Switch",
    ]
    one = status.outlets[1]
    assert (one.enabled, one.powered, one.power, one.voltage, one.current) == (True, None, 65.0, 123.0, 0.6)
    three = status.outlets[3]
    assert (three.enabled, three.power, three.voltage) == (False, 0.0, 0.0)
    assert fake.logins == 1


async def test_set_outlet_sends_web_ui_payload(pdu):
    fake, client = pdu
    await client.set_outlet(6, False)
    assert fake.enabled[6] is False
    assert (
        "PUT",
        "/api/overview/outlet/enable",
        {"outletEnConfs": {"outlet_id": 6, "outlet_enable": 0}},
    ) in fake.requests

    await client.set_outlet(6, True)
    assert fake.enabled[6] is True
    assert (await client.get_status()).outlets[6].enabled is True


async def test_reboot(pdu):
    fake, client = pdu
    await client.reboot_outlet(2)
    await client.reboot_outlet(ALL_OUTLETS)
    assert fake.reboots == [2, ALL_OUTLETS]


async def test_bad_outlet_number(pdu):
    _, client = pdu
    with pytest.raises(ValueError):
        await client.set_outlet(7, True)


async def test_relogin_when_token_is_dropped(pdu):
    fake, client = pdu
    await client.get_status()
    fake.tokens.clear()  # e.g. the PDU rebooted
    status = await client.get_status()
    assert status.serial_number == "TESTSERIAL01"
    assert fake.logins == 2


async def test_wrong_password(aiohttp_server):
    fake = FakePdu()
    server = await aiohttp_server(fake.app())
    async with aiohttp.ClientSession() as session:
        client = TrendnetPdu(session, server.host, USERNAME, "nope", port=server.port)
        with pytest.raises(TrendnetPduAuthError):
            await client.login()


async def test_unreachable():
    async with aiohttp.ClientSession() as session:
        client = TrendnetPdu(session, "127.0.0.1", USERNAME, PASSWORD, port=9, request_timeout=2)
        with pytest.raises(TrendnetPduConnectionError):
            await client.get_status()
