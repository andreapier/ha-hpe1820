"""Optional PoE measurements shared by all entities on a page."""

from homeassistant.components.sensor import SensorDeviceClass as Class
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, KEY_COORDINATOR, KEY_DEVICE

POWER = (Class.POWER, UnitOfPower.WATT)
SYSTEM = {
    "total_power": ("PoE budget", *POWER),
    "consumed_power": ("PoE consumption", *POWER),
    "remaining": ("PoE remaining", *POWER),
    "utilization": ("PoE utilization", None, PERCENTAGE),
    "power_status": ("PoE status", None, None),
    "management": ("PoE management mode", None, None),
}
PORT = {
    "output_power": ("power", *POWER),
    "output_voltage": ("voltage", Class.VOLTAGE, UnitOfElectricPotential.VOLT),
    "output_current": ("current", Class.CURRENT, UnitOfElectricCurrent.MILLIAMPERE),
    "temperature": ("temperature", Class.TEMPERATURE, UnitOfTemperature.CELSIUS),
    "max_power": ("maximum power", *POWER),
    "class_val": ("power class", None, None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    device = data[KEY_DEVICE]
    groups = {"system": SYSTEM, "dashboard": {"sys_up_time": ("Uptime", None, None)}}
    groups.update({port: PORT for port, _ in device.ports})
    async_add_entities([ConnectionSensor(device, key, label) for key, label in DIAGNOSTICS.items()])
    async_add_entities(
        [
            PoeSensor(data[KEY_COORDINATOR], device, source, key, description)
            for source, group in groups.items()
            for key, description in group.items()
        ]
    )


class PoeSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, device, source, key, description):
        super().__init__(coordinator)
        self.monitor = device.monitor
        self._expiry_timer = None
        self.source = source
        self.key = key
        name, self._attr_device_class, self._attr_native_unit_of_measurement = description
        if self._attr_native_unit_of_measurement:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_name = name if source in ("system", "dashboard") else f"Port {source.zfill(2)} {name}"
        self._attr_unique_id = f"{device.serial_number}_{source}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device.serial_number)})

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.monitor.subscribe(self.source))
        self.async_on_remove(self._cancel_expiry)

    @callback
    def _cancel_expiry(self):
        if self._expiry_timer is not None:
            self._expiry_timer.cancel()
            self._expiry_timer = None

    @callback
    def _handle_coordinator_update(self):
        self._cancel_expiry()
        remaining = self.monitor.remaining(self.source)
        if remaining > 0:
            self._expiry_timer = self.hass.loop.call_later(remaining, self._handle_coordinator_update)
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        if self.monitor.remaining(self.source) <= 0:
            return None
        return self.monitor.samples.get(self.source, {}).get(self.key)

    @property
    def available(self):
        return super().available and self.native_value is not None


DIAGNOSTICS = {
    "last_success": "Last successful communication",
    "last_power": "Last power measurement",
    "response_ms": "Port summary response time",
    "failures": "Consecutive failed operations",
    "renewals": "Session renewals",
}


class ConnectionSensor(SensorEntity):
    """Report local observations even during consecutive failed polls."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, device, key, label):
        self.device = device
        self.key = key
        self._attr_name = label
        self._attr_unique_id = f"{device.serial_number}_diagnostic_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device.serial_number)})
        if key in ("last_success", "last_power"):
            self._attr_device_class = Class.TIMESTAMP
        elif key == "response_ms":
            self._attr_device_class = Class.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
            self._attr_state_class = SensorStateClass.MEASUREMENT

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.device.diagnostic_listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.device.diagnostic_listeners.discard(self.async_write_ha_state))

    @property
    def native_value(self):
        return self.device.diagnostics.get(self.key)
