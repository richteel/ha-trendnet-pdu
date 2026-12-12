"""Power-cycle buttons for the TRENDnet PDU integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import ALL_OUTLETS, OUTLET_COUNT, TrendnetPduError
from .const import DOMAIN
from .coordinator import TrendnetPduConfigEntry, TrendnetPduCoordinator
from .entity import TrendnetPduEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrendnetPduConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a power-cycle button per outlet, plus one for all outlets."""
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = [
        TrendnetPduRebootButton(coordinator, number) for number in range(1, OUTLET_COUNT + 1)
    ]
    entities.append(TrendnetPduRebootAllButton(coordinator))
    async_add_entities(entities)


class _RebootButtonBase(TrendnetPduEntity, ButtonEntity):
    _attr_device_class = ButtonDeviceClass.RESTART
    _target: int

    async def async_press(self) -> None:
        """Ask the PDU to power-cycle."""
        try:
            await self.coordinator.client.reboot_outlet(self._target)
        except TrendnetPduError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err


class TrendnetPduRebootButton(_RebootButtonBase):
    """Power-cycles one outlet (the Reboot button in the web interface)."""

    _attr_translation_key = "outlet_reboot"

    def __init__(self, coordinator: TrendnetPduCoordinator, outlet: int) -> None:
        """Initialise the button."""
        super().__init__(coordinator, "reboot", outlet)
        self._target = outlet


class TrendnetPduRebootAllButton(_RebootButtonBase):
    """Power-cycles every outlet. Disabled by default because it is drastic."""

    _attr_translation_key = "reboot_all"
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: TrendnetPduCoordinator) -> None:
        """Initialise the button."""
        super().__init__(coordinator, "reboot_all")
        self._target = ALL_OUTLETS
