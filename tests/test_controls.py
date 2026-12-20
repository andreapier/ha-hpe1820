from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hpe1820.number import PowerLimit
from custom_components.hpe1820.pages import Page, ports
from custom_components.hpe1820.select import PortSelect
from custom_components.hpe1820.switch import HighPower

from .data.responses import GET_POS_STATUS


@pytest.fixture
def data(device, coordinator, client):
    client.inventory = ports(GET_POS_STATUS)
    client.configure = AsyncMock()
    client.get_poe_state.return_value = {"1": True, "2": False}
    return {"device": device, "coordinator": coordinator}


async def test_controls(data, client):
    high = HighPower(data, "1", "high_power", "PoE+")
    assert high.is_on is False
    assert not high.entity_registry_enabled_default
    await high.async_turn_on()
    client.configure.assert_awaited_with("1", high_power_mode_sel="dot3at")
    limit = PowerLimit(data, "1", "limit", "Power limit")
    assert limit.native_value is None
    assert limit.native_max_value == 15.4
    await limit.async_set_native_value(10.123)
    client.configure.assert_awaited_with("1", power_limit_type_sel="user", power_limit="10123")
    client.configure.side_effect = ValueError("Invalid change")
    with pytest.raises(HomeAssistantError):
        await high.async_turn_off()


async def test_selects(data, client):
    priority = PortSelect(data, "1", "priority", "Priority")
    assert priority.current_option == "None"
    await priority.async_select_option("High")
    client.configure.assert_awaited_with("1", priority_sel="critical")
    detection = PortSelect(data, "1", "detection", "Detection")
    await detection.async_select_option("Dot3af/at + Pre-Standard")
    client.configure.assert_awaited_with("1", power_detect_type_sel="4pt_dot3af_leg")
    schedule = PortSelect(data, "1", "schedule", "Schedule")
    assert not schedule.available
    monitor = data["device"].monitor
    monitor.subscribe("schedules")
    client.page = AsyncMock(
        return_value=Page(
            '<select name="schedule_sel[]"><option value="none" selected>None</option>'
            '<option value="7">Office</option></select>'
        )
    )
    await monitor.poll(client, client.inventory)
    assert schedule.options == ["None", "Office"]
    await schedule.async_select_option("Office")
    client.configure.assert_awaited_with("1", schedule="Office")


async def test_entity_registry(hass, config_entry, device, mocker):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er

    device._client.inventory = ports(GET_POS_STATUS)
    config_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    mocker.patch("custom_components.hpe1820.Hpe1820Device", return_value=device)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entries = er.async_entries_for_config_entry(er.async_get(hass), config_entry.entry_id)
    enabled = {entry.unique_id for entry in entries if not entry.disabled}
    assert enabled == {f"{config_entry.entry_id}_hpe1820_{p}" for p in ("1", "2")}
    assert len(entries) == 36
    assert config_entry.unique_id == device.serial_number
    assert not device.monitor.subscribers
