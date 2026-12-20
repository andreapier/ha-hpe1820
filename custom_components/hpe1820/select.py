"""PoE choices use the display labels from firmware 02.19."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN, KEY_DEVICE
from .controls import PortControl

# Firmware presents the three priority levels one step below their internal names.
CHOICES = {
    "priority": ("priority_sel", {"high": "critical", "low": "high", "none": "low"}),
    "detection": (
        "power_detect_type_sel",
        {"dot3af_at": "4pt_dot3af", "dot3af_at_legacy": "4pt_dot3af_leg"},
    ),
    "limit_mode": ("power_limit_type_sel", {"class": "dot3af", "user": "user"}),
    "schedule": ("schedule", {}),
}


async def async_setup_entry(hass, entry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PortSelect(data, port, key) for port, _ in data[KEY_DEVICE].ports for key in CHOICES])


class PortSelect(PortControl, SelectEntity):
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.key == "schedule":
            self.async_on_remove(self.device.monitor.subscribe("schedules"))

    @property
    def options(self):
        if self.key == "schedule":
            return list(self.device.monitor.samples.get("schedules", {}))
        return list(CHOICES[self.key][1])

    @property
    def current_option(self):
        value = getattr(self.current, self.key, None)
        if self.key == "schedule" or value is None:
            return value
        return value.lower().replace(" + pre-standard", "_legacy").replace("/", "_")

    @property
    def available(self):
        return super().available and self.current_option in self.options

    async def async_select_option(self, option):
        if option not in self.options:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_choice")
        field, values = CHOICES[self.key]
        await self.apply(**{field: values.get(option, option)})
