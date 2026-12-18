"""Set a user-defined PoE power limit in watts."""

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfPower

from .const import DOMAIN, KEY_DEVICE
from .controls import PortControl


async def async_setup_entry(hass, entry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PowerLimit(data, port, "limit", "PoE power limit") for port, _ in data[KEY_DEVICE].ports])


class PowerLimit(PortControl, NumberEntity):
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_step = 0.001
    _attr_native_min_value = 3
    _attr_mode = NumberMode.BOX

    @property
    def native_max_value(self):
        return 30 if self.current and self.current.high_power else 15.4

    @property
    def native_value(self):
        if self.current and self.current.limit_mw is not None:
            return self.current.limit_mw / 1000
        return None

    async def async_set_native_value(self, value):
        await self.apply(power_limit_type_sel="user", power_limit=str(round(value * 1000)))
