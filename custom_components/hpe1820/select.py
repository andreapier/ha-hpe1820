"""PoE choices use the display labels from firmware 02.19."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN, KEY_DEVICE
from .controls import PortControl

# Firmware presents the three priority levels one step below their internal names.
CHOICES = {
    "priority": ("PoE priority", "priority_sel", {"High": "critical", "Low": "high", "None": "low"}),
    "detection": (
        "PoE detection",
        "power_detect_type_sel",
        {"Dot3af/at": "4pt_dot3af", "Dot3af/at + Pre-Standard": "4pt_dot3af_leg"},
    ),
    "limit_mode": ("PoE limit mode", "power_limit_type_sel", {"Class": "dot3af", "User": "user"}),
    "schedule": ("PoE schedule", "schedule", {}),
}


async def async_setup_entry(hass, entry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            PortSelect(data, port, key, label)
            for port, _ in data[KEY_DEVICE].ports
            for key, (label, _, _) in CHOICES.items()
        ]
    )


class PortSelect(PortControl, SelectEntity):
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.key == "schedule":
            self.async_on_remove(self.device.monitor.subscribe("schedules"))

    @property
    def options(self):
        if self.key == "schedule":
            return list(self.device.monitor.samples.get("schedules", {}))
        return list(CHOICES[self.key][2])

    @property
    def current_option(self):
        return getattr(self.current, self.key, None)

    @property
    def available(self):
        return super().available and self.current_option in self.options

    async def async_select_option(self, option):
        if option not in self.options:
            raise HomeAssistantError("Unknown PoE option")
        _, field, values = CHOICES[self.key]
        await self.apply(**{field: values.get(option, option)})
