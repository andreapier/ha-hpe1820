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
    assert {cookie.key: cookie.value for cookie in session.cookie_jar} == {"SID": "test_cookie"}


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
    mocker.spy(session.cookie_jar, "update_cookies")

    await client.logout()

    assert requests == [{}]
    session.cookie_jar.update_cookies.assert_called_once_with({"SID": None})


@pytest.mark.parametrize(("enabled", "mode"), [(True, "enabled"), (False, "disabled")])
async def test_client_set_poe_status(switch_server, enabled, mode):
    client, requests = await switch_server("POST", "/htdocs/pages/base/poe_port_cfg_modal.lsp", web.Response())

    await client.set_poe_state("1", enabled)

    assert requests == [
        {
            "admin_mode_sel[]": mode,
            "schedule_sel[]": "none",
            "priority_sel[]": "low",
            "high_power_mode_sel[]": "disable",
            "power_detect_type_sel[]": "4pt_dot3af",
            "power_limit_type_sel[]": "dot3af",
            "power_limit": "",
            "intfStr": "1",
            "b_modal1_clicked": "b_modal1_submit",
        }
    ]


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
