"""End-to-end tests of the integration inside Home Assistant."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, mock_restore_cache_with_extra_data

from custom_components.trendnet_pdu import api
from custom_components.trendnet_pdu.const import DOMAIN
from tests.fake_pdu import PASSWORD, USERNAME


def _patch_port(fake):
    """Point the client at the fake PDU's random port."""
    original = api.TrendnetPdu.__init__

    def init(self, session, host, username, password, **kwargs):
        kwargs["port"] = fake.server.port
        original(self, session, host, username, password, **kwargs)

    return patch.object(api.TrendnetPdu, "__init__", init)


async def _setup(hass: HomeAssistant, fake) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="TPI-06",
        unique_id="TESTSERIAL01",
        data={CONF_HOST: "127.0.0.1", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, fake_pdu) -> None:
    with _patch_port(fake_pdu):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM

        bad = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "127.0.0.1", CONF_USERNAME: USERNAME, CONF_PASSWORD: "wrong"},
        )
        assert bad["errors"] == {"base": "invalid_auth"}

        good = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "127.0.0.1", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD},
        )
        await hass.async_block_till_done()
    assert good["type"] is FlowResultType.CREATE_ENTRY
    assert good["title"] == "TPI-06"
    assert good["result"].unique_id == "TESTSERIAL01"


async def test_entities_use_outlet_numbers(hass: HomeAssistant, fake_pdu) -> None:
    with _patch_port(fake_pdu):
        await _setup(hass, fake_pdu)

        # Entity ids come from outlet numbers, not the names on the PDU.
        assert hass.states.get("switch.tpi_06_outlet_1").state == "on"
        assert hass.states.get("switch.tpi_06_outlet_3").state == "off"
        assert hass.states.get("switch.tpi_06_outlet_1").name == "TPI-06 Outlet 1"
        assert float(hass.states.get("sensor.tpi_06_outlet_1_power").state) == 65.0
        assert float(hass.states.get("sensor.tpi_06_outlet_2_voltage").state) == 123.0
        assert float(hass.states.get("sensor.tpi_06_outlet_5_current").state) == 0.6
        assert hass.states.get("sensor.tpi_06_outlet_1_name").state == "Genesis"
        assert hass.states.get("sensor.tpi_06_outlet_6_name").state == "KVM Switch"
        assert float(hass.states.get("sensor.tpi_06_total_power").state) == 138.8
        assert float(hass.states.get("sensor.tpi_06_total_current").state) == 2.1
        assert float(hass.states.get("sensor.tpi_06_input_voltage").state) == 110.0
        assert float(hass.states.get("sensor.tpi_06_frequency").state) == 60.0
        # The PDU reports 94.8 ℉. The test instance uses metric units, so Home
        # Assistant converts it; this proves the °F unit was recognised.
        temperature = hass.states.get("sensor.tpi_06_temperature")
        assert round(float(temperature.state), 1) == 34.9
        assert temperature.attributes["unit_of_measurement"] == "°C"
        assert hass.states.get("button.tpi_06_outlet_1_power_cycle") is not None

        registry = er.async_get(hass)
        assert registry.async_get("switch.tpi_06_outlet_1").unique_id == "TESTSERIAL01_outlet_1_switch"
        # The drastic "all outlets" button is registered but disabled.
        assert registry.async_get("button.tpi_06_power_cycle_all_outlets").disabled_by is not None
        assert hass.states.get("button.tpi_06_power_cycle_all_outlets") is None


async def test_rename_on_pdu_keeps_entity_ids(hass: HomeAssistant, fake_pdu) -> None:
    with _patch_port(fake_pdu):
        entry = await _setup(hass, fake_pdu)
        fake_pdu.names[1] = "Renamed"
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    assert hass.states.get("sensor.tpi_06_outlet_1_name").state == "Renamed"
    assert hass.states.get("switch.tpi_06_outlet_1").name == "TPI-06 Outlet 1"


async def test_switch_and_button(hass: HomeAssistant, fake_pdu) -> None:
    with _patch_port(fake_pdu):
        await _setup(hass, fake_pdu)

        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": "switch.tpi_06_outlet_6"}, blocking=True
        )
        assert fake_pdu.enabled[6] is False
        assert hass.states.get("switch.tpi_06_outlet_6").state == "off"

        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.tpi_06_outlet_6"}, blocking=True
        )
        assert fake_pdu.enabled[6] is True

        await hass.services.async_call(
            "button", "press", {"entity_id": "button.tpi_06_outlet_4_power_cycle"}, blocking=True
        )
        assert fake_pdu.reboots == [4]


async def test_wrong_password_starts_reauth(hass: HomeAssistant, fake_pdu) -> None:
    with _patch_port(fake_pdu):
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="TPI-06",
            unique_id="TESTSERIAL01",
            data={CONF_HOST: "127.0.0.1", CONF_USERNAME: USERNAME, CONF_PASSWORD: "old"},
        )
        entry.add_to_hass(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_energy_sensors_accumulate(hass: HomeAssistant, fake_pdu) -> None:
    clock = [1000.0]
    with (
        _patch_port(fake_pdu),
        patch("custom_components.trendnet_pdu.sensor.monotonic", lambda: clock[0]),
    ):
        entry = await _setup(hass, fake_pdu)
        state = hass.states.get("sensor.tpi_06_outlet_1_energy")
        assert float(state.state) == 0.0
        assert state.attributes["device_class"] == "energy"
        assert state.attributes["state_class"] == "total_increasing"
        assert state.attributes["unit_of_measurement"] == "kWh"
        assert hass.states.get("sensor.tpi_06_outlet_1_energy").name == "TPI-06 Outlet 1 energy"

        clock[0] += 36.0
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    # Outlet 1 draws 65 W in the fake PDU: 65 W x 36 s = 0.00065 kWh.
    assert float(hass.states.get("sensor.tpi_06_outlet_1_energy").state) == pytest.approx(0.00065)
    assert float(hass.states.get("sensor.tpi_06_outlet_3_energy").state) == 0.0
    # Total power is 138.8 W: 138.8 W x 36 s = 0.001388 kWh.
    assert float(hass.states.get("sensor.tpi_06_total_energy").state) == pytest.approx(0.001388)


async def test_energy_total_survives_restart(hass: HomeAssistant, fake_pdu) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State("sensor.tpi_06_outlet_2_energy", "12.5"),
                {"native_value": 12.5, "native_unit_of_measurement": "kWh"},
            )
        ],
    )
    with _patch_port(fake_pdu):
        await _setup(hass, fake_pdu)
    assert float(hass.states.get("sensor.tpi_06_outlet_2_energy").state) == 12.5
