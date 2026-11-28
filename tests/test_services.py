from functools import partial

from custom_components.hpe1820 import services
from custom_components.hpe1820.const import DOMAIN


async def test_service_update_state(hass, config_entry, device, coordinator):
    # Ensure `update_state` triggers a full refresh
    hass.data[DOMAIN][config_entry.entry_id] = {
        "device": device,
        "coordinator": coordinator,
    }
    hass.services.async_register(DOMAIN, "update_state", partial(services.update_state, hass, config_entry.entry_id))

    await hass.services.async_call(DOMAIN, "update_state", blocking=True)
    assert device.update.call_count == 1
    assert device.update.call_args == ()
