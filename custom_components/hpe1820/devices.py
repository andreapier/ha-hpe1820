"""Serialized transactions with one switch."""

import asyncio
import logging
from contextlib import asynccontextmanager

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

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
        self.monitor = Monitor()
        self.dashboard = {}

    @property
    def ports(self):
        return self._ports.items()

    @property
    def serial_number(self):
        return self._serial_number

    async def _login(self):
        await self._client.login(self._config.data[CONF_USERNAME], self._config.data[CONF_PASSWORD])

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
            if self._client.authenticated:
                self._client.renew = self._login
            else:
                await self._login()
            try:
                yield
            except BaseException:
                await self._logout()
                raise
            finally:
                self._client.renew = None

    async def update(self):
        async with self.transaction():
            snapshot = await self._client.get_poe_state()
            if self._serial_number is None:
                self._serial_number = await self._client.get_serial_number()
                self.dashboard = self._client.dashboard
            for port in snapshot.keys() & self._ports.keys():
                if snapshot[port] != self._ports[port]:
                    self.monitor.changed(port)
            await self.monitor.poll(self._client, snapshot)
            self._ports = snapshot
            return snapshot

    def get_port_state(self, port):
        if port not in self._ports:
            raise ValueError(f"Unknown port {port}")
        return self._ports[port]

    async def set_port_state(self, port, state):
        self.get_port_state(port)
        try:
            async with self.transaction():
                await self._client.set_poe_state(port, state)
                self.monitor.changed(port)
                self._ports = {**self._ports, port: state}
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
            await self._client.configure(port, **changes)
            self.monitor.changed(port)
            self._ports = await self._client.get_poe_state()
            return self._ports
