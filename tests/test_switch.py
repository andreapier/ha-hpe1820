import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry

from custom_components.hpe1820.const import DOMAIN
from custom_components.hpe1820.switch import PoePortSwitch, async_setup_entry


@pytest.mark.asyncio
async def test_async_setup_entry_in_use(hass, config_entry, device, coordinator):
    # Ensure the async setup all poe ports
    hass.data[DOMAIN][config_entry.entry_id] = {
        "device": device,
        "coordinator": coordinator,
    }

    def ensure_only_in_use(ports):
        assert len(ports) == 2

    await async_setup_entry(hass, config_entry, ensure_only_in_use)


class TestPoePortSwitch:
    def test_switch_name(self, hass, device, coordinator):
        # Ensure the switch has the right name
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.name == "01"

    def test_switch_name_with_system_ip(self, hass, config_entry, device, coordinator):
        # The ip doesn't change the Entity name
        hass.config_entries.async_update_entry(config_entry, data={"system_ip": "127.0.0.1"})
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.name == "01"

    def test_switch_entity_id(self, hass, device, coordinator):
        # Ensure the switch has a valid Entity ID
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.entity_id == "switch.hpe1820_test_serial_number_01"

    def test_switch_entity_id_with_system_ip(self, hass, config_entry, device, coordinator):
        # The IP address does not affect the entity ID.
        hass.config_entries.async_update_entry(config_entry, data={"system_ip": "127.0.0.1"})
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.entity_id == "switch.hpe1820_test_serial_number_01"

    def test_switch_unique_id(self, hass, device, coordinator):
        # Ensure the switch has the right unique ID
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.unique_id == "test_id"

    def test_switch_icon(self, hass, device, coordinator):
        # Ensure the switch has the right icon
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)
        assert entity.icon == "hass:power-standby"

    def test_switch_is_off(self, hass, device, coordinator):
        # Ensure the switch attribute is_on has the right status False
        entity = PoePortSwitch(hass, "test_id", "2", "02", coordinator, device)
        assert entity.is_on is False

    def test_switch_is_on(self, hass, device, coordinator):
        # Ensure the switch attribute is_on has the right status True
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)

        assert entity.is_on is True

    async def test_switch_device_info(self, hass, config_entry, device, mocker):
        config_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
        mocker.patch("custom_components.hpe1820.Hpe1820Device", return_value=device)

        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

        registry = device_registry.async_get(hass)
        (registered_device,) = device_registry.async_entries_for_config_entry(registry, config_entry.entry_id)
        assert registered_device.identifiers == {(DOMAIN, device.serial_number)}
        assert registered_device.via_device_id is None

    async def test_switch_async_turn_off(self, hass, device, coordinator):
        # Ensure turn_off executes the command and updates the state
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)

        await entity.async_turn_off()

        assert device._ports["1"] is False
        assert device._client.set_poe_state.call_count == 1
        assert device._client.set_poe_state.call_args.args == ("1", False)

    async def test_switch_async_turn_off_with_error(self, hass, device, coordinator):
        # Ensure turn_off does not updates the state if error occurs
        device._client.set_poe_state.side_effect = Exception("Unexpected error")
        entity = PoePortSwitch(hass, "test_id", "1", "01", coordinator, device)

        with pytest.raises(HomeAssistantError):
            await entity.async_turn_off()

        assert device._ports["1"] is True
        assert device._client.set_poe_state.call_count == 1
        assert device._client.set_poe_state.call_args.args == ("1", False)

    async def test_switch_async_turn_on(self, hass, device, coordinator):
        # Ensure turn_on executes the command and updates the state
        entity = PoePortSwitch(hass, "test_id", "2", "02", coordinator, device)

        await entity.async_turn_on()

        assert device._ports["2"] is True
        assert device._client.set_poe_state.call_count == 1
        assert device._client.set_poe_state.call_args.args == ("2", True)

    async def test_switch_async_turn_on_with_error(self, hass, device, coordinator):
        # Ensure turn_on does not updates the state if error occurs
        device._client.set_poe_state.side_effect = Exception("Unexpected error")
        entity = PoePortSwitch(hass, "test_id", "2", "02", coordinator, device)

        with pytest.raises(HomeAssistantError):
            await entity.async_turn_on()

        assert device._ports["2"] is False
        assert device._client.set_poe_state.call_count == 1
        assert device._client.set_poe_state.call_args.args == ("2", True)
