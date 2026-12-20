from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hpe1820.const import DOMAIN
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
    high = HighPower(data, "1", "high_power")
    assert high.is_on is False
    assert not high.entity_registry_enabled_default
    await high.async_turn_on()
    client.configure.assert_awaited_with("1", high_power_mode_sel="dot3at")
    limit = PowerLimit(data, "1", "limit")
    assert limit.native_value is None
    assert limit.native_max_value == 15.4
    await limit.async_set_native_value(10.123)
    client.configure.assert_awaited_with("1", power_limit_type_sel="user", power_limit="10123")
    client.configure.side_effect = ValueError("Invalid change")
    with pytest.raises(HomeAssistantError):
        await high.async_turn_off()


async def test_selects(data, client):
    priority = PortSelect(data, "1", "priority")
    assert priority.current_option == "None"
    await priority.async_select_option("High")
    client.configure.assert_awaited_with("1", priority_sel="critical")
    detection = PortSelect(data, "1", "detection")
    await detection.async_select_option("Dot3af/at + Pre-Standard")
    client.configure.assert_awaited_with("1", power_detect_type_sel="4pt_dot3af_leg")
    schedule = PortSelect(data, "1", "schedule")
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
    assert enabled == {f"{config_entry.entry_id}_hpe1820_{p}" for p in ("1", "2")} | {
        f"{device.serial_number}_{p}_{k}" for p in ("1", "2") for k in ("fault", "delivering")
    }
    assert len(entries) == 47
    assert config_entry.unique_id == device.serial_number
    assert not device.monitor.subscribers


async def test_restore_class_without_postponing_refresh(data, client, mocker):
    coordinator = data["coordinator"]
    schedule = mocker.spy(coordinator, "_schedule_refresh")
    notify = mocker.Mock()
    remove = coordinator.async_add_listener(notify)
    schedule.reset_mock()
    try:
        mode = PortSelect(data, "1", "limit_mode")
        assert mode.current_option == "Class"
        await mode.async_select_option("Class")
        client.configure.assert_awaited_once_with("1", power_limit_type_sel="dot3af")
        notify.assert_called_once()
        schedule.assert_not_called()
    finally:
        remove()


def test_status_and_alias(data, client):
    from custom_components.hpe1820.binary_sensor import PortState
    from custom_components.hpe1820.pages import descriptions

    device = data["device"]
    text = """var aDataSet = [['<input value="1">','1','Camera &amp; AP','','','','','','']];var aColumns"""
    device.aliases = descriptions(text, client.inventory)
    delivery = PortState(data["coordinator"], device, "1", "delivering")
    fault = PortState(data["coordinator"], device, "1", "fault")
    assert delivery.translation_placeholders == {"port": "01 – Camera & AP"}
    assert not delivery.is_on and not fault.is_on
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    assert delivery.is_on
    client.inventory = ports(GET_POS_STATUS.replace("'Searching', 'None'", "'Fault', 'Overload'"))
    assert fault.is_on and not delivery.is_on
    assert fault.extra_state_attributes["fault_reason"] == "Overload"


@pytest.mark.parametrize(("language", "title"), [("en", "Port 09 PoE fault"), ("it", "Porta 09 anomalia PoE")])
async def test_localized_controls(hass, language, title):
    from homeassistant.helpers.translation import async_get_translations

    entries = await async_get_translations(hass, language, "entity", {DOMAIN})
    assert entries["component.hpe1820.entity.binary_sensor.fault.name"].format(port="09") == title
    actions = await async_get_translations(hass, language, "services", {DOMAIN})
    assert actions["component.hpe1820.services.set_poe.name"] == (
        "Imposta PoE sulle porte" if language == "it" else "Set PoE on ports"
    )
