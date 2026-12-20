import pytest
import voluptuous as vol

from custom_components.hpe1820.const import DOMAIN, KEY_DEVICE


class TestOptionsFlow:
    @pytest.fixture(autouse=True)
    def setup(self, hass, config_entry, device):
        self.hass = hass
        self.config_entry = config_entry
        # Mock integration setup
        config_entry.add_to_hass(hass)
        hass.data[DOMAIN][config_entry.entry_id] = {
            KEY_DEVICE: device,
        }

    async def test_form_fields(self, hass, config_entry):
        # Ensure form is loaded with the correct fields
        form = await hass.config_entries.options.async_init(
            config_entry.entry_id, context={"show_advanced_options": False}
        )
        assert form["type"] == "form"
        assert form["step_id"] == "init"
        assert form["errors"] == {}
        assert list(form["data_schema"].schema.keys()) == [
            "monitoring_profile",
            "scan_interval",
        ]
        for value in (-1, 0, 29):
            with pytest.raises(vol.Invalid):
                form["data_schema"]({"monitoring_profile": "Conservative", "scan_interval": value})

    async def test_form_submit_successful_empty(self, hass, config_entry):
        # Ensure an empty form can be submitted successfully
        form = await hass.config_entries.options.async_init(
            config_entry.entry_id, context={"show_advanced_options": False}
        )
        # Test
        result = await hass.config_entries.options.async_configure(
            form["flow_id"],
            user_input={},
        )
        await hass.async_block_till_done()
        # Check HA config
        assert result["type"] == "create_entry"
        assert result["title"] == "Hpe1820"
        assert result["data"] == {"monitoring_profile": "Conservative", "scan_interval": 120}

    # async def test_form_submit_invalid_type(self, hass, config_entry):
    #     # Ensure it fails if a user submits an option with an invalid type
    #     form = await hass.config_entries.options.async_init(
    #         config_entry.entry_id, context={"show_advanced_options": False}
    #     )
    #     # Test
    #     with pytest.raises(InvalidData) as excinfo:
    #         await hass.config_entries.options.async_configure(
    #             form["flow_id"],
    #             user_input={
    #                 "areas_arm_home": "1",
    #             },
    #         )
    #         await hass.async_block_till_done()
    #     assert excinfo.value.schema_errors["areas_arm_home"] == "Not a list"

    # async def test_form_submit_invalid_input(self, hass, config_entry):
    #     # Ensure it fails if a user submits an option not in the allowed list
    #     form = await hass.config_entries.options.async_init(
    #         config_entry.entry_id, context={"show_advanced_options": False}
    #     )
    #     # Test
    #     with pytest.raises(InvalidData) as excinfo:
    #         await hass.config_entries.options.async_configure(
    #             form["flow_id"],
    #             user_input={
    #                 "areas_arm_home": [
    #                     (3, "Garden"),
    #                 ],
    #             },
    #         )
    #         await hass.async_block_till_done()
    #     assert excinfo.value.schema_errors["areas_arm_home"] == "(3, 'Garden') is not a valid option"

    async def test_form_submit_successful_with_identifier(self, hass, config_entry):
        # Ensure users can submit an option just by using the option ID
        form = await hass.config_entries.options.async_init(
            config_entry.entry_id, context={"show_advanced_options": False}
        )
        # Test
        result = await hass.config_entries.options.async_configure(
            form["flow_id"],
            user_input={
                "scan_interval": 30,
            },
        )
        await hass.async_block_till_done()
        # Check HA config
        assert result["type"] == "create_entry"
        assert result["title"] == "Hpe1820"
        assert result["data"] == {
            "monitoring_profile": "Conservative",
            "scan_interval": 30,
        }
        assert config_entry.options == {"monitoring_profile": "Conservative", "scan_interval": 30}


def test_legacy_intervals():
    from custom_components.hpe1820.const import safe_interval

    assert [safe_interval(v) for v in (-1, 0, 1, 30, 120, None)] == [30, 30, 30, 30, 120, 120]
