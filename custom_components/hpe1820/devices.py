"""Serialized transactions with one switch."""

import asyncio
import logging
from contextlib import asynccontextmanager
from time import monotonic

from aiohttp import ClientError
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.util import dt as dt_util

from .const import CONF_PROFILE, DEFAULT_PROFILE, PROFILES
from .monitor import Monitor

_LOGGER = logging.getLogger(__name__)


class Hpe1820Device:
    def __init__(self, config, client):
        self._config = config
        self._client = client
        self._ports = {}
        self._serial_number = None
        self._lock = asyncio.Lock()
        self._closed = False
        self.monitor = Monitor(
            PROFILES.get(config.options.get(CONF_PROFILE, DEFAULT_PROFILE).lower(), PROFILES[DEFAULT_PROFILE])
        )
        self.dashboard = {}
        self.aliases = {}
        self.pending_status = set()
        self.diagnostics = {"failures": 0, "renewals": 0}
        self.diagnostic_listeners = set()

    def port_name(self, port):
        alias = self.aliases.get(port)
        return port.zfill(2) + (f" – {alias}" if alias else "")

    @property
    def ports(self):
        return self._ports.items()

    @property
    def serial_number(self):
        return self._serial_number

    async def _login(self):
        await self._client.login(self._config.data[CONF_USERNAME], self._config.data[CONF_PASSWORD])

    async def _renew(self):
        await self._login()
        self.diagnostics["renewals"] += 1

    async def _logout(self):
        if self._client.authenticated:
            try:
                await self._client.logout()
            except Exception:
                _LOGGER.warning("Switch logout failed. The session may remain until it expires")

    async def close(self):
        """Wait for active work before releasing the switch session."""
        async with self._lock:
            self._closed = True
            await self._logout()

    @asynccontextmanager
    async def transaction(self):
        async with self._lock:
            if self._closed:
                raise RuntimeError("Switch connection closed")
            try:
                if self._client.authenticated:
                    self._client.renew = self._renew
                else:
                    await self._login()
                yield
            except BaseException as exc:
                self.monitor.baseline.clear()
                if isinstance(exc, Exception):
                    self.diagnostics["failures"] += 1
                await self._logout()
                raise
            else:
                self.diagnostics["failures"] = 0
                self.diagnostics["last_success"] = dt_util.utcnow()
            finally:
                self._client.renew = None
                for notify in tuple(self.diagnostic_listeners):
                    notify()

    async def update(self):
        async with self.transaction():
            started = monotonic()
            snapshot = await self._client.get_poe_state()
            self.diagnostics["response_ms"] = round((monotonic() - started) * 1000, 1)
            if self._serial_number is None:
                self._serial_number = await self._client.get_serial_number()
                self.dashboard = self._client.dashboard
                try:
                    async with asyncio.timeout(4):
                        self.aliases = await self._client.get_descriptions()
                except (ClientError, TimeoutError, ValueError):
                    _LOGGER.warning("Port descriptions unavailable, using port numbers")
            for port in snapshot.keys() & self._ports.keys():
                if snapshot[port] != self._ports[port]:
                    self.monitor.changed(port)
            if await self.monitor.poll(self._client, snapshot):
                self.diagnostics["last_power"] = dt_util.utcnow()
            self.pending_status.clear()
            self._ports = snapshot
            return snapshot

    def get_port_state(self, port):
        if port not in self._ports:
            raise ValueError(f"Unknown port {port}")
        return self._ports[port]

    def _invalidate(self, port):
        self.pending_status.add(port)
        self.monitor.changed(port)

    async def set_ports(self, ports, state):
        """Serialize the whole batch. Never replay a possibly applied write."""
        completed = []
        async with self.transaction():
            for port in ports:
                self.get_port_state(port)
            for port in ports:
                try:
                    changed = await self._client.set_poe_state(port, state)
                except Exception as exc:
                    self._invalidate(port)
                    raise BatchError(port, completed) from exc
                if changed or self._ports[port] != state:
                    self._invalidate(port)
                self._ports = {**self._ports, port: state}
                completed.append(port)

    async def set_port_state(self, port, state):
        self.get_port_state(port)
        try:
            await self.set_ports([port], state)
            return True
        except Exception as exc:
            _LOGGER.error("PoE change failed for port %s: %s", port, exc)
            return False

    @property
    def inventory(self):
        return self._client.inventory

    async def configure(self, port, **changes):
        async with self.transaction():
            self.get_port_state(port)
            try:
                changed = await self._client.configure(port, **changes)
            except Exception:
                self._invalidate(port)
                raise
            if changed:
                self._invalidate(port)
            self._ports = await self._client.get_poe_state()
            self.pending_status.clear()
            return self._ports


class BatchError(Exception):
    """Stop a batch at the first unverified port."""

    def __init__(self, port, completed):
        super().__init__(port)
        self.port = port
        self.completed = completed
