from unittest.mock import AsyncMock

import pytest

from custom_components.hpe1820.monitor import Monitor, measurements
from custom_components.hpe1820.pages import Page, ports
from custom_components.hpe1820.sensor import PORT, PoeSensor

from .data.responses import GET_POS_STATUS


def page(**cells):
    return Page("".join(f'<td id="{key}">{value}</td>' for key, value in cells.items()))


def test_measurements():
    data = measurements(page(total_power=185000, consumed_power=92500), "system")
    assert data["remaining"] == data["consumed_power"] == 92.5
    assert data["utilization"] == 50
    result = measurements(
        page(interface=9, output_power=8400, max_power="Class", output_voltage=52, output_current=162, temperature=38),
        "9",
    )
    assert result == dict(output_power=8.4, output_voltage=52, output_current=162, temperature=38, class_val=None)
    with pytest.raises(ValueError):
        measurements(page(total_power=0, consumed_power="timeout"), "system")


async def test_poll_budget(client, mocker):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic", return_value=0)
    monitor = Monitor()
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    client.page = AsyncMock(
        side_effect=[page(interface=1, output_power=1500), TimeoutError(), page(interface=1, output_power=0)]
    )
    await monitor.poll(client, client.inventory)
    client.page.assert_not_called()
    unsubscribe = monitor.subscribe("1")
    monitor.subscribe("system")
    await monitor.poll(client, client.inventory)
    await monitor.poll(client, client.inventory)
    assert monitor.samples["1"]["output_power"] == 1.5
    assert client.page.call_count == 1
    clock.return_value = 120
    await monitor.poll(client, client.inventory)
    client.page.assert_called_with("poe_cfg.lsp")
    clock.return_value = 1019
    await monitor.poll(client, client.inventory)
    assert client.page.call_count == 2
    clock.return_value = 1020
    await monitor.poll(client, client.inventory)
    assert monitor.samples["1"]["output_power"] == 0
    unsubscribe()
    assert "1" not in monitor.samples


def test_optional_sensor(device, coordinator):
    sensor = PoeSensor(coordinator, device, "1", "output_power", PORT["output_power"])
    assert not sensor.entity_registry_enabled_default
    assert not sensor.available
    device.monitor.samples["1"] = {"output_power": 3.5}
    device.monitor.expires["1"] = float("inf")
    assert sensor.native_value == 3.5
    assert sensor.native_unit_of_measurement == "W"


async def test_sampling_cadence(client, mocker):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic")

    async def read(path):
        clock.return_value += 0.2
        return page(total_power=185000, consumed_power=42000)

    client.page = AsyncMock(side_effect=read)
    monitor = Monitor()
    monitor.subscribe("system")
    for start in [0, 30, 118, 119.9, 240, 360]:
        clock.return_value = start
        await monitor.poll(client, {})
    assert client.page.await_count == 4


async def test_invalidate_and_expire(client, device, coordinator, mocker):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic", return_value=0)
    monitor = device.monitor
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    client.page = AsyncMock(return_value=page(interface=1, output_power=1500))
    sensor = PoeSensor(coordinator, device, "1", "output_power", PORT["output_power"])
    monitor.subscribe("1")
    monitor.subscribe("system")
    await monitor.poll(client, {"1": True})
    assert sensor.native_value == 1.5
    assert await device.set_port_state("1", False)
    assert not sensor.available
    assert await device.set_port_state("1", True)
    clock.return_value = 120
    await monitor.poll(client, {"1": True})
    assert sensor.native_value == 1.5
    clock.return_value = 601
    assert not sensor.available


def test_bad_field_isolated():
    data = measurements(page(interface=1, temperature="bad", output_power=7000), "1")
    assert data["output_power"] == 7 and "temperature" not in data
    data = measurements(page(total_power=185000, consumed_power="timeout"), "system")
    assert data["total_power"] == 185 and "utilization" not in data


async def test_bad_page_backoff(client, mocker):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic", return_value=0)
    monitor = Monitor()
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    client.page = AsyncMock(side_effect=[page(interface=2), page(total_power=185000), page(total_power=185000)])
    monitor.subscribe("1")
    monitor.subscribe("system")
    for start in [0, 120, 240]:
        clock.return_value = start
        await monitor.poll(client, {"1": True})
    assert monitor.retry_after["1"] == 900
    assert monitor.samples["system"]["total_power"] == 185
    assert [call.args[0] for call in client.page.await_args_list][1:] == ["poe_cfg.lsp"] * 2


async def test_adaptive_rotation(client, mocker):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic", return_value=0)
    monitor = Monitor()
    monitor.subscribe("1")
    monitor.subscribe("2")
    client.inventory = ports(GET_POS_STATUS)
    client.page = AsyncMock(return_value=page(interface=1, output_power=0))
    await monitor.poll(client, {"1": True, "2": False})
    clock.return_value = 120
    await monitor.poll(client, {"1": True, "2": False})
    assert client.page.await_count == 1
    client.inventory = ports(GET_POS_STATUS.replace("Searching", "Delivering Power"))
    await monitor.poll(client, {"1": True, "2": False})
    assert client.page.await_count == 2
    assert all(call.args[0].endswith("intfStr=1") for call in client.page.await_args_list)
    client.inventory = ports(GET_POS_STATUS.replace("Enabled", "Disabled"))
    await monitor.poll(client, {"1": False, "2": False})
    assert "1" not in monitor.samples


async def test_active_port_first(client):
    monitor = Monitor()
    monitor.subscribe("1")
    monitor.subscribe("2")
    client.inventory = ports(
        GET_POS_STATUS.replace("'Disabled', 'None', 'None'", "'Enabled', 'None', 'None'").replace(
            "Searching", "Delivering Power", 1
        )
    )
    client.page = AsyncMock(return_value=page(interface=1, output_power=1234))
    await monitor.poll(client, {"1": True, "2": True})
    client.page.assert_awaited_once_with("poe_port_cfg_details.lsp?intfStr=1")


@pytest.mark.parametrize("spacing", [30, 60, 120])
async def test_profiles_share_page(client, mocker, spacing):
    clock = mocker.patch("custom_components.hpe1820.monitor.monotonic", return_value=0)
    monitor = Monitor(spacing)
    monitor.interval = 30
    monitor.subscribe("system")
    monitor.subscribe("system")
    client.page = AsyncMock(return_value=page(total_power=185000, consumed_power=12000))
    await monitor.poll(client, {})
    clock.return_value = spacing - 2
    await monitor.poll(client, {})
    assert client.page.await_count == 1
    clock.return_value = spacing
    await monitor.poll(client, {})
    assert client.page.await_count == 2
    assert monitor.energy["system"] == pytest.approx(12 * spacing / 3600000)


def test_energy_gaps():
    monitor = Monitor()

    def sample(time, watts):
        monitor.samples["9"] = {"output_power": watts}
        monitor.integrate("9", time)
        monitor.expires["9"] = time + 240

    sample(0, 10)
    sample(120, 20)
    assert monitor.energy["9"] == pytest.approx(0.0005)
    sample(600, 30)
    sample(610, None)
    sample(620, 10)
    monitor.changed("9")
    sample(630, 10)
    assert monitor.energy["9"] == pytest.approx(0.0005)


async def test_restore_energy(hass, device, coordinator, mocker):
    from custom_components.hpe1820.sensor import EnergySensor

    entity = EnergySensor(coordinator, device, "1")
    entity.hass = hass
    entity.entity_id = "sensor.test_port_energy"
    mocker.patch.object(entity, "async_get_last_sensor_data", return_value=mocker.Mock(native_value=1.25))
    cleanup = []
    mocker.patch.object(entity, "async_on_remove", side_effect=cleanup.append)
    await entity.async_added_to_hass()
    assert entity.native_value == 1.25
    assert entity.native_unit_of_measurement == "kWh"
    assert "1" not in device.monitor.baseline
    for unsubscribe in reversed(cleanup):
        unsubscribe()
    assert not device.monitor.subscribers
