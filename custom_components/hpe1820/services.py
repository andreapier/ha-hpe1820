import logging

import voluptuous as vol
from aiohttp import ClientError
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, KEY_COORDINATOR, KEY_DEVICE
from .devices import BatchError

_LOGGER = logging.getLogger(__name__)


async def update_state(hass: HomeAssistant, config_id: str, call: ServiceCall):
    _LOGGER.debug(f"update_state | Triggered action {call.service}")
    coordinator = hass.data[DOMAIN][config_id][KEY_COORDINATOR]
    await coordinator.async_refresh()


def port_number(value):
    """Accept positive port numbers, including zero-padded strings."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, str))
        or not str(value).isascii()
        or not str(value).isdigit()
        or int(value) < 1
    ):
        raise vol.Invalid("Invalid port number")
    return int(value)


SET_POE_SCHEMA = vol.Schema(
    {
        vol.Required("ports"): vol.All([port_number], vol.Length(min=1)),
        vol.Required("enabled"): cv.boolean,
        vol.Optional("config_entry_id"): cv.string,
    }
)


async def set_poe(hass: HomeAssistant, call: ServiceCall):
    target = call.data.get("config_entry_id")
    entries = [
        entry
        for key, entry in hass.data[DOMAIN].items()
        if isinstance(entry, dict)
        and KEY_DEVICE in entry
        and KEY_COORDINATOR in entry
        and (target is None or key == target)
    ]
    if len(entries) != 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="choose_switch")
    device = entries[0][KEY_DEVICE]
    coordinator = entries[0][KEY_COORDINATOR]
    by_number = {int(name): name for name, _ in device.ports if name.isdecimal()}
    numbers = list(dict.fromkeys(call.data["ports"]))
    missing = [str(n) for n in numbers if n not in by_number]
    if missing:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_ports",
            translation_placeholders={"ports": ", ".join(missing)},
        )
    try:
        await device.set_ports([by_number[n] for n in numbers], call.data["enabled"])
    except BatchError as exc:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="batch_failed",
            translation_placeholders={"port": exc.port, "completed": ", ".join(exc.completed) or "—"},
        ) from exc
    except (ClientError, TimeoutError, ValueError, RuntimeError) as exc:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="batch_unavailable") from exc
    finally:
        coordinator.publish_ports(dict(device.ports))
