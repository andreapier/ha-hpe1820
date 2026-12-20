"""Operational PoE states from the regular port summary."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, KEY_COORDINATOR, KEY_DEVICE


async def async_setup_entry(hass, entry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    device = data[KEY_DEVICE]
    async_add_entities(
        [
            PortState(data[KEY_COORDINATOR], device, port, key, label)
            for port, _ in device.ports
            for key, label in (("delivering", "delivering power"), ("fault", "PoE fault"))
        ]
    )


class PortState(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, device, port, key, label):
        super().__init__(coordinator)
        self.device = device
        self.port = port
        self.key = key
        self._attr_unique_id = f"{device.serial_number}_{port}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device.serial_number)})
        self._attr_name = f"Port {device.port_name(port)} {label}"
        if key == "fault":
            self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        else:
            self._attr_device_class = BinarySensorDeviceClass.POWER

    @property
    def available(self):
        return super().available and self.port in self.device.inventory

    @property
    def is_on(self):
        if self.port not in self.device.inventory:
            return None
        if self.key == "delivering" and not self.device.get_port_state(self.port):
            return False
        return getattr(self.device.inventory.get(self.port), self.key, None)

    @property
    def extra_state_attributes(self):
        info = self.device.inventory.get(self.port)
        if info:
            return {"status": info.status, "fault_reason": info.fault_reason}
        return {}
