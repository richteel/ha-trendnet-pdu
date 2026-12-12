"""Base entity for the TRENDnet PDU integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Outlet
from .const import DEFAULT_MODEL, DOMAIN, MANUFACTURER
from .coordinator import TrendnetPduCoordinator


class TrendnetPduEntity(CoordinatorEntity[TrendnetPduCoordinator]):
    """Common device info and naming.

    Entities are named by outlet *number* ("Outlet 1 Power"), never by the
    name stored on the PDU, so renaming an outlet on the PDU does not change
    any entity id or display name. The PDU's names are exposed separately as
    "Outlet N Name" sensors.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: TrendnetPduCoordinator, key: str, outlet: int | None = None) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.unique_id or entry.entry_id
        self._outlet_number = outlet
        if outlet is None:
            self._attr_unique_id = f"{device_id}_{key}"
        else:
            self._attr_unique_id = f"{device_id}_outlet_{outlet}_{key}"
            self._attr_translation_placeholders = {"outlet": str(outlet)}

        data = coordinator.data
        connections = set()
        if data.mac_address:
            connections.add((CONNECTION_NETWORK_MAC, data.mac_address.lower()))
        # The device name is the config entry title, fixed when the PDU was
        # added. It is not refreshed from the PDU's "System Name".
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            connections=connections,
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=DEFAULT_MODEL,
            serial_number=data.serial_number,
            sw_version=data.firmware_version,
            configuration_url=coordinator.client.base_url,
        )

    @property
    def outlet(self) -> Outlet | None:
        """Current data for this entity's outlet."""
        if self._outlet_number is None or self.coordinator.data is None:
            return None
        return self.coordinator.data.outlets.get(self._outlet_number)
