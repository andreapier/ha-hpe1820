"""Exercise the full login, read, change and logout lifecycle over HTTP."""

from collections import Counter

import pytest
from aiohttp import ClientResponseError, ClientSession, DummyCookieJar, web

from custom_components.hpe1820.client import Hpe1820Client
from custom_components.hpe1820.devices import Hpe1820Device

from .data.responses import GET_POS_STATUS, GET_SERIAL_NUMBER
from .test_client import modal


@pytest.fixture
async def switch(aiohttp_server, socket_enabled, config_entry):
    calls = Counter()
    state = {"expiry": None, "enabled": "enabled"}

    async def handle(request):
        name = request.path.rsplit("/", 1)[1]
        calls[name] += 1
        if name == "login.lua":
            if state["expiry"] == "full":
                return web.Response(status=503)
            response = web.json_response({"error": ""})
            response.set_cookie("SID", str(calls[name]))
            return response
        if name == "login.lsp":
            return web.Response(text='<div id="login_form_container"></div>')
        assert request.cookies.get("SID") == str(calls["login.lua"])
        if name == "logout.lsp":
            raise web.HTTPSeeOther("/htdocs/login/login.lsp")
        if name == "port_summary.lsp":
            return web.Response(status=404)
        if name == "dashboard.lsp":
            return web.Response(text=GET_SERIAL_NUMBER)
        if name == "poe_port_cfg.lsp":
            if state["expiry"] and calls[name] > 1:
                reason = state["expiry"]
                if reason != "repeat":
                    state["expiry"] = None
                if reason == "redirect":
                    raise web.HTTPSeeOther("/htdocs/login/login.lsp")
                if reason == "html":
                    return web.Response(text='<div id="login_form_container"></div>')
                return web.Response(status=401)
            return web.Response(text=GET_POS_STATUS.replace('value="1"', 'value="9"'))
        if request.method == "POST":
            calls["writes"] += 1
            if state["expiry"] == "post":
                raise web.HTTPUnauthorized()
            state["enabled"] = (await request.post())["admin_mode_sel[]"]
            return web.Response(text="var post_success = true;")
        if state["expiry"] == "verify" and calls["writes"]:
            state["expiry"] = None
            raise web.HTTPUnauthorized()
        return web.Response(text=modal(state["enabled"]))

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", handle)
    server = await aiohttp_server(app)
    async with ClientSession(cookie_jar=DummyCookieJar()) as session:
        client = Hpe1820Client(session, f"{server.host}:{server.port}")
        yield Hpe1820Device(config_entry, client), calls, state


async def test_shared_login(switch):
    device, calls, _ = switch
    await device.update()
    await device.update()
    assert await device.set_port_state("1", False)
    assert await device.set_port_state("1", True)
    assert calls["login.lua"] == 1
    assert calls["logout.lsp"] == 0
    await device.close()
    await device.close()
    assert calls["logout.lsp"] == 1
    with pytest.raises(RuntimeError):
        await device.update()


@pytest.mark.parametrize("reason", ["redirect", "html", "401"])
async def test_expired_read(switch, reason):
    device, calls, state = switch
    await device.update()
    state["expiry"] = reason
    assert await device.update() == {"1": True, "2": False}
    assert calls["login.lua"] == 2
    assert calls["poe_port_cfg.lsp"] == 3
    assert device.diagnostics["renewals"] == 1
    await device.close()


async def test_retry_limit(switch):
    device, calls, state = switch
    await device.update()
    state["expiry"] = "repeat"
    with pytest.raises(ClientResponseError) as error:
        await device.update()
    assert error.value.status == 401
    assert calls["login.lua"] == 2


async def test_full_session_table(switch):
    device, calls, state = switch
    state["expiry"] = "full"
    with pytest.raises(ClientResponseError) as error:
        await device.update()
    assert error.value.status == 503
    assert calls == {"login.lua": 1}


@pytest.mark.parametrize("reason", ["post", "verify"])
async def test_no_write_replay(switch, reason):
    device, calls, state = switch
    await device.update()
    state["expiry"] = reason
    assert await device.set_port_state("1", False) is (reason == "verify")
    assert calls["writes"] == 1
    assert calls["login.lua"] == (2 if reason == "verify" else 1)
    await device.close()


@pytest.mark.parametrize("shutdown", [True, False])
async def test_release_session(hass, config_entry, device, mocker, shutdown):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    config_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    mocker.patch("custom_components.hpe1820.Hpe1820Device", return_value=device)
    device._client.authenticated = True
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    device._client.logout.assert_not_awaited()
    if shutdown:
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()
    else:
        assert await hass.config_entries.async_unload(config_entry.entry_id)
    device._client.logout.assert_awaited_once()


async def test_noop_reads_current_form(switch):
    device, calls, state = switch
    await device.update()
    assert await device.set_port_state("1", True)
    assert calls["writes"] == 0
    state["enabled"] = "disabled"
    assert await device.set_port_state("1", True)
    assert calls["writes"] == 1
    assert calls["port_summary.lsp"] == 1
    await device.close()
