"""Outlet on/off switches for the TRENDnet PDU integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .api import OUTLET_COUNT, TrendnetPduError
from .const import COMMAND_REFRESH_DELAY, DOMAIN
from .coordinator import TrendnetPduConfigEntry, TrendnetPduCoordinator
from .entity import TrendnetPduEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrendnetPduConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one switch per outlet."""
    coordinator = entry.runtime_data
    async_add_entities(TrendnetPduOutletSwitch(coordinator, number) for number in range(1, OUTLET_COUNT + 1))


class TrendnetPduOutletSwitch(TrendnetPduEntity, SwitchEntity):
    """Turns an outlet's relay on or off."""

    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_translation_key = "outlet"

    def __init__(self, coordinator: TrendnetPduCoordinator, outlet: int) -> None:
        """Initialise the switch."""
        super().__init__(coordinator, "switch", outlet)
        self._cancel_refresh: CALLBACK_TYPE | None = None

    @property
    def available(self) -> bool:
        """Unavailable if the PDU did not report this outlet."""
        outlet = self.outlet
        return super().available and outlet is not None and outlet.enabled is not None

    @property
    def is_on(self) -> bool | None:
        """Relay state."""
        outlet = self.outlet
        return outlet.enabled if outlet else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Whether the outlet is actually powered (lags during power-on delay)."""
        outlet = self.outlet
        if outlet is None or outlet.powered is None:
            return None
        return {"powered": outlet.powered}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the outlet on."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the outlet off."""
        await self._async_set(False)

    async def _async_set(self, on: bool) -> None:
        assert self._outlet_number is not None
        try:
            await self.coordinator.client.set_outlet(self._outlet_number, on)
        except TrendnetPduError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        # Show the new state straight away, then confirm with the PDU once its
        # power on/off delay has had time to run.
        if (outlet := self.outlet) is not None:
            outlet.enabled = on
        self.async_write_ha_state()
        if self._cancel_refresh is not None:
            self._cancel_refresh()
        self._cancel_refresh = async_call_later(self.hass, COMMAND_REFRESH_DELAY, self._async_delayed_refresh)

    async def _async_delayed_refresh(self, _now: Any) -> None:
        self._cancel_refresh = None
        await self.coordinator.async_request_refresh()

    async def async_will_remove_from_hass(self) -> None:
        """Cancel a pending refresh."""
        if self._cancel_refresh is not None:
            self._cancel_refresh()
            self._cancel_refresh = None
        await super().async_will_remove_from_hass()
