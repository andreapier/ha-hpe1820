import logging
import re as regex
from collections.abc import Awaitable, Callable
from urllib.parse import urljoin, urlsplit

from aiohttp import ClientSession, ClientTimeout
from aiohttp.client_exceptions import ClientResponseError
from aiohttp.client_reqrep import RequestInfo

from .pages import Page, Port, descriptions, ports

_LOGGER = logging.getLogger(__name__)


class Hpe1820Client:
    def __init__(self, session: ClientSession, host: str, protocol: str = "http"):
        self._base_url = f"{protocol}://{host}"
        self._session = session
        self._cookies: dict[str, str] = {}
        self.renew: Callable[[], Awaitable[None]] | None = None
        self.inventory: dict[str, Port] = {}
        self.dashboard: dict[str, str] = {}

    @property
    def authenticated(self) -> bool:
        return bool(self._cookies.get("SID"))

    async def login(self, username: str, password: str):
        payload = {"username": username, "password": password}

        try:
            async with await self._http_post("/htdocs/login/login.lua", payload) as raw_response:
                response = await raw_response.json()
                if response["error"] or not raw_response.cookies.get("SID") or not raw_response.cookies["SID"].value:
                    url = self._get_full_url("/htdocs/login/login.lua")
                    raise ClientResponseError(RequestInfo(url, "POST", {}), (), status=401)
                self._cookies = {"SID": raw_response.cookies["SID"].value}
        except ClientResponseError as err:
            _LOGGER.error(f"login | Login failed: {err}")
            raise err

    async def logout(self):
        try:
            async with await self._http_get("/htdocs/pages/main/logout.lsp") as response:
                response.raise_for_status()
        finally:
            self._cookies.clear()

    async def _read(self, name: str) -> str:
        """Renew a reused session at most once. Never replay a form submission."""
        url = "/htdocs/pages/base/" + name
        while True:
            async with await self._http_get(url) as response:
                text = await response.text()
                expired = (
                    response.status == 401
                    or (
                        300 <= response.status < 400
                        and urlsplit(response.headers.get("Location", "")).path.endswith("login.lsp")
                    )
                    or regex.search(r"""id=["']login_form_container["']""", text)
                )
                if not expired:
                    response.raise_for_status()
                    return text
                self._cookies.clear()
                if self.renew is None:
                    raise ClientResponseError(response.request_info, response.history, status=401)
            renew, self.renew = self.renew, None
            await renew()

    async def page(self, name):
        return Page(await self._read(name))

    async def get_poe_state(self) -> dict[str, bool]:
        self.inventory = ports(await self._read("poe_port_cfg.lsp"))
        return {name: p.enabled for name, p in self.inventory.items()}

    async def get_descriptions(self):
        return descriptions(await self._read("port_summary.lsp"), self.inventory)

    async def set_poe_state(self, port: str, status: bool):
        return await self.configure(port, admin_mode_sel="enabled" if status else "disabled")

    async def _configuration(self, page, port, index, *, enabling=False):
        # Firmware 02.19 replaces the radio group with a capacity notice on
        # standard ports. Never infer a mode from a missing control alone.
        if "high_power_mode_sel" not in page.values and page.cells.get("high_power_mode", "").startswith(
            "The maximum number of High Power Mode (PoE+) ports are already in use."
        ):
            if enabling:
                raise ValueError("No PoE+ capacity available")
            current = ports(await self._read("poe_port_cfg.lsp")).get(port)
            if not current or current.index != index or current.high_power:
                raise ValueError("Cannot confirm standard PoE mode")
            page.values["high_power_mode_sel"] = "disable"
        return page.configuration(index)

    async def configure(self, port, **changes):
        index = self.inventory[port].index
        path = "poe_port_cfg_modal.lsp"
        url = f"{path}?intfStr={index}"
        page = await self.page(url)
        config = await self._configuration(page, port, index, enabling=changes.get("high_power_mode_sel") == "dot3at")
        if "schedule" in changes:
            changes["schedule_sel"] = page.schedules[changes.pop("schedule")]
        if not changes.keys() <= config.keys() - {"intfStr"}:
            raise ValueError("Unsupported PoE setting")
        if all(config[k] == v for k, v in changes.items()):
            return False
        config.update(changes)
        if config["power_limit_type_sel"] == "user":
            maximum = 30000 if config["high_power_mode_sel"] == "dot3at" else 15400
            if not 3000 <= int(config["power_limit"]) <= maximum:
                raise ValueError("Power limit incompatible with PoE mode")
        payload = {k + "[]" if k.endswith("_sel") else k: v for k, v in config.items()}
        payload["b_modal1_clicked"] = "b_modal1_submit"
        async with await self._http_post("/htdocs/pages/base/" + path, payload) as response:
            if not regex.search(r"\bvar\s+post_success\s*=\s*true\s*;", await response.text()):
                raise ValueError("Switch did not confirm the PoE change")
        actual = await self._configuration(await self.page(url), port, index)
        for key, value in config.items():
            if key == "power_limit" and config["power_limit_type_sel"] == "dot3af":
                continue
            if actual[key] != value:
                raise ValueError(f"PoE verification failed for {key}")

        return True

    async def get_serial_number(self):
        self.dashboard = (await self.page("dashboard.lsp")).cells
        if not self.dashboard.get("serial_number"):
            raise ValueError("Missing switch serial number")
        return self.dashboard["serial_number"]

    async def _http_get(self, url: str):
        full_url = self._get_full_url(url)
        return await self._session.get(
            full_url, allow_redirects=False, cookies=self._cookies, timeout=ClientTimeout(total=10)
        )

    async def _http_post(self, url: str, payload):
        full_url = self._get_full_url(url)
        response = await self._session.post(
            full_url, allow_redirects=False, data=payload, cookies=self._cookies, timeout=ClientTimeout(total=10)
        )
        response.raise_for_status()
        return response

    def _get_full_url(self, path: str):
        return urljoin(self._base_url, path)
