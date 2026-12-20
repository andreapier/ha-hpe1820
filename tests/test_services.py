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


async def test_batch(hass, config_entry, device, coordinator):
    from unittest.mock import call

    from custom_components.hpe1820.binary_sensor import PortState
    from custom_components.hpe1820.pages import ports
    from custom_components.hpe1820.sensor import FaultReason

    from .data.responses import GET_POS_STATUS

    client = device._client
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    hass.data[DOMAIN][config_entry.entry_id] = {"device": device, "coordinator": coordinator}
    delivery = PortState(coordinator, device, "1", "delivering")
    fault = PortState(coordinator, device, "1", "fault")
    reason = FaultReason(coordinator, device, "1")
    assert delivery.is_on
    await hass.services.async_call(DOMAIN, "set_poe", {"ports": ["01", 1, 2], "enabled": False}, blocking=True)
    assert client.set_poe_state.await_args_list == [call("1", False), call("2", False)]
    client.login.assert_awaited_once()
    assert delivery.is_on is None and fault.is_on is None
    assert delivery.extra_state_attributes == {} and reason.native_value is None
    assert dict(device.ports) == {"1": False, "2": False}
    from custom_components.hpe1820.devices import Hpe1820Device

    client.inventory = ports(GET_POS_STATUS)
    client.get_poe_state.return_value = {"1": False, "2": False}
    await Hpe1820Device.update(device)
    assert delivery.is_on is False and fault.is_on is False
    assert reason.native_value == "None"


async def test_batch_validation(hass, config_entry, device, coordinator):
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    data = {"device": device, "coordinator": coordinator}
    hass.data[DOMAIN][config_entry.entry_id] = data
    hass.data[DOMAIN]["second"] = data
    with pytest.raises(ServiceValidationError) as error:
        await hass.services.async_call(DOMAIN, "set_poe", {"ports": [1], "enabled": True}, blocking=True)
    assert error.value.translation_key == "choose_switch"
    with pytest.raises(ServiceValidationError) as error:
        await hass.services.async_call(
            DOMAIN,
            "set_poe",
            {"ports": [1, 13], "enabled": True, "config_entry_id": config_entry.entry_id},
            blocking=True,
        )
    assert error.value.translation_key == "invalid_ports"
    device._client.set_poe_state.assert_not_awaited()


async def test_partial_batch(hass, config_entry, device, coordinator):
    import pytest
    from homeassistant.exceptions import HomeAssistantError

    hass.data[DOMAIN][config_entry.entry_id] = {"device": device, "coordinator": coordinator}
    device._ports["3"] = True
    device._client.set_poe_state.side_effect = [True, TimeoutError()]
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(DOMAIN, "set_poe", {"ports": [1, 2, 3], "enabled": False}, blocking=True)
    assert error.value.translation_placeholders == {"completed": "1", "port": "2"}
    assert device._client.set_poe_state.await_count == 2
    assert coordinator.data == {"1": False, "2": False, "3": True}
    assert device.pending_status == {"1", "2"}
