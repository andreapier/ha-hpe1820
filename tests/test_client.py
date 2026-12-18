import pytest
from aiohttp import web
from aiohttp.client_exceptions import ClientResponseError

from custom_components.hpe1820.client import Hpe1820Client

from .data.responses import GET_POS_STATUS, GET_SERIAL_NUMBER


def test_client_constructor(session):
    # Ensure that the client is initialized correctly
    client = Hpe1820Client(session, "test_ip", "test_protocol")
    assert client._session == session
    assert client._base_url == "test_protocol://test_ip"


def test_client_constructor_with_default(session):
    # Ensure that the client is initialized correctly with default protocol
    client = Hpe1820Client(session, "test_ip")
    assert client._session == session
    assert client._base_url == "http://test_ip"


@pytest.fixture
def switch_server(aiohttp_server, session, socket_enabled):
    async def start(method, path, response):
        requests = []
        app = web.Application()

        async def handle(request):
            requests.append(dict(await request.post()))
            return response

        app.router.add_route(method, path, handle)
        server = await aiohttp_server(app)
        return Hpe1820Client(session, f"{server.host}:{server.port}"), requests

    return start


async def test_client_login_successful_adds_cookie(switch_server, session):
    response = web.json_response({"error": ""}, headers={"Set-Cookie": "SID=test_cookie"})
    client, requests = await switch_server("POST", "/htdocs/login/login.lua", response)

    await client.login("test_username", "test_password")

    assert requests == [{"username": "test_username", "password": "test_password"}]
    assert client._cookies == {"SID": "test_cookie"}


@pytest.mark.parametrize(
    ("username", "password", "status"),
    [
        ("wrong_username", "test_password", 401),
        ("test_username", "wrong_password", 401),
        ("test_username", "test_password", 200),
    ],
)
async def test_client_login_failure_does_not_add_cookie(switch_server, session, username, password, status):
    response = web.json_response({"error": "auth error"}, status=status, headers={"Set-Cookie": "SID=test_cookie"})
    client, requests = await switch_server("POST", "/htdocs/login/login.lua", response)

    with pytest.raises(ClientResponseError) as error:
        await client.login(username, password)

    assert error.value.status == 401
    assert requests == [{"username": username, "password": password}]
    assert not list(session.cookie_jar)


async def test_client_logout_successful_removes_cookie(switch_server, mocker, session):
    client, requests = await switch_server("GET", "/htdocs/pages/main/logout.lsp", web.Response())
    client._cookies = {"SID": "test_cookie"}

    await client.logout()

    assert requests == [{}]
    assert not client._cookies


async def test_client_get_poe_status(switch_server):
    client, requests = await switch_server(
        "GET", "/htdocs/pages/base/poe_port_cfg.lsp", web.Response(text=GET_POS_STATUS)
    )
    assert await client.get_poe_state() == {"1": True, "2": False}
    assert requests == [{}]


async def test_client_get_serial_number(switch_server):
    client, requests = await switch_server(
        "GET", "/htdocs/pages/base/dashboard.lsp", web.Response(text=GET_SERIAL_NUMBER)
    )
    assert await client.get_serial_number() == "TEST_SERIAL_NUMBER"
    assert requests == [{}]


def modal(admin="enabled"):
    return f"""
    <input type="hidden" name="intfStr" value="9">
    <input type="radio" name="admin_mode_sel[]" checked value="{admin}">
    <input type="radio" name="priority_sel[]" checked value="critical">
    <input type="radio" name="high_power_mode_sel[]" checked value="dot3at">
    <input type="radio" name="power_detect_type_sel[]" checked value="4pt_dot3af_leg">
    <input type="radio" name="power_limit_type_sel[]" checked value="user">
    <select name="schedule_sel[]"><option value="2" selected>Office hours</option></select>
    <input type="text" name="power_limit" value="21">
    <input type="hidden" name="power_limit" value="21000">
    """


@pytest.mark.parametrize(
    "outcome", ["success", "rejected", "unexpected", "unchanged", "missing", "wrong_port", "partial"]
)
async def test_verified_write(aiohttp_server, session, socket_enabled, outcome):
    requests = []

    async def handle(request):
        if request.method == "POST":
            requests.append(dict(await request.post()))
            if outcome == "unexpected":
                return web.Response(text="Please log in")
            flag = "false" if outcome == "rejected" else "true"
            return web.Response(text=f"var post_success = {flag};")
        assert request.query["intfStr"] == "9"
        html = modal("disabled" if requests and outcome != "unchanged" else "enabled")
        if outcome == "partial" and requests:
            html = html.replace("critical", "low")
        if outcome == "missing":
            html = html.replace("priority_sel", "missing")
        if outcome == "wrong_port":
            html = html.replace('value="9"', 'value="8"')
        return web.Response(text=html)

    app = web.Application()
    app.router.add_route("*", "/htdocs/pages/base/poe_port_cfg_modal.lsp", handle)
    server = await aiohttp_server(app)
    client = Hpe1820Client(session, f"{server.host}:{server.port}")
    from custom_components.hpe1820.pages import ports

    client.inventory = ports(GET_POS_STATUS.replace('value="1"', 'value="9"'))
    if outcome == "success":
        await client.set_poe_state("1", False)
    else:
        with pytest.raises(ValueError):
            await client.set_poe_state("1", False)
    if outcome in ("missing", "wrong_port"):
        assert not requests
    else:
        assert requests == [
            {
                "admin_mode_sel[]": "disabled",
                "priority_sel[]": "critical",
                "schedule_sel[]": "2",
                "high_power_mode_sel[]": "dot3at",
                "power_detect_type_sel[]": "4pt_dot3af_leg",
                "power_limit_type_sel[]": "user",
                "power_limit": "21000",
                "intfStr": "9",
                "b_modal1_clicked": "b_modal1_submit",
            }
        ]


@pytest.mark.parametrize("text", ["login", "aDataSet = []; var aColumns", GET_POS_STATUS.replace("Enabled", "unknown")])
def test_bad_table(text):
    from custom_components.hpe1820.pages import ports

    with pytest.raises(ValueError):
        ports(text)


async def test_refuse_implicit_limit_reduction(session, mocker):
    from custom_components.hpe1820.pages import Page, ports

    client = Hpe1820Client(session, "test")
    client.inventory = ports(GET_POS_STATUS.replace('value="1"', 'value="9"'))
    mocker.patch.object(client, "page", return_value=Page(modal()))
    post = mocker.patch.object(client, "_http_post")
    with pytest.raises(ValueError, match="incompatible"):
        await client.configure("1", high_power_mode_sel="disable")
    post.assert_not_awaited()


def test_form_rejects_bad_choices():
    from custom_components.hpe1820.pages import Page

    with pytest.raises(ValueError, match="Unrecognized"):
        Page(modal().replace("critical", "unknown")).configuration("9")


@pytest.mark.parametrize("case", ["standard", "conflict", "unknown", "enable"])
async def test_capacity_notice(session, mocker, case):
    from custom_components.hpe1820.pages import Page

    client = Hpe1820Client(session, "test")
    text = modal().replace("high_power_mode_sel", "hidden")
    if case != "unknown":
        text += '<td id="high_power_mode">The maximum number of High Power Mode (PoE+) ports are already in use.</td>'
    table = GET_POS_STATUS.replace('value="1"', 'value="9"')
    if case == "conflict":
        table = table.replace("'Disabled', 'Dot3af/at'", "'Enabled', 'Dot3af/at'")
    read = mocker.patch.object(client, "_read", return_value=table)
    if case == "standard":
        config = await client._configuration(Page(text), "1", "9")
        assert config["high_power_mode_sel"] == "disable"
        read.assert_awaited_once()
    else:
        with pytest.raises(ValueError):
            await client._configuration(Page(text), "1", "9", enabling=case == "enable")
