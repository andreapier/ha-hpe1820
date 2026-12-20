"""Common configuration entity behavior for a single PoE interface."""

from aiohttp import ClientError
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, KEY_COORDINATOR, KEY_DEVICE


class PortControl(CoordinatorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, data, port, key, label):
        super().__init__(data[KEY_COORDINATOR])
        self.device = data[KEY_DEVICE]
        self.port = port
        self.key = key
        self._attr_unique_id = f"{self.device.serial_number}_{port}_{key}"
        self._attr_name = f"Port {self.device.port_name(port)} {label}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, self.device.serial_number)})

    @property
    def current(self):
        return self.device.inventory.get(self.port)

    @property
    def available(self):
        return super().available and self.current is not None

    async def apply(self, **changes):
        try:
            snapshot = await self.device.configure(self.port, **changes)
        except (ClientError, TimeoutError, ValueError, KeyError) as exc:
            raise HomeAssistantError(f"Unable to verify {self.name}: {exc}") from exc
        self.coordinator.publish_ports(snapshot)
