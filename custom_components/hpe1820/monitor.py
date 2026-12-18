"""Demand-driven PoE sampling within the normal polling transaction."""

import asyncio
import logging
from collections import Counter
from math import isfinite
from time import monotonic

from aiohttp import ClientError

_LOGGER = logging.getLogger(__name__)
MIN_INTERVAL = 120
SCHEDULER_JITTER = 1  # Home Assistant rounds scheduled refreshes to whole seconds.
BACKOFF = 900


def numeric(value):
    number = float(value)
    if not isfinite(number):
        raise ValueError("Invalid measurement")
    return number


def measurements(page, source):
    cells = page.cells
    if source == "schedules":
        if not page.schedules:
            raise ValueError("Missing PoE schedules")
        return page.schedules
    if source == "dashboard":
        return {"sys_up_time": cells["sys_up_time"]}
    if source == "system":
        total = numeric(cells["total_power"]) / 1000
        used = numeric(cells["consumed_power"]) / 1000
        if total <= 0 or used < 0:
            raise ValueError("Invalid PoE budget")
        mode = page.values.get("power_mgmt_mode_sel")
        return {
            "total_power": total,
            "consumed_power": used,
            "remaining": total - used,
            "utilization": round(100 * used / total, 2),
            "power_status": cells.get("power_status"),
            "management": {"static_pri": "Static", "dynamic_pri": "Dynamic"}.get(mode),
        }
    if cells.get("interface") != source:
        raise ValueError("Wrong PoE detail interface")
    result = {"class_val": cells.get("class_val")}
    for key in ("output_voltage", "output_current", "temperature", "output_power", "max_power"):
        if key not in cells or (key == "max_power" and cells[key] == "Class"):
            continue
        result[key] = numeric(cells[key]) / (1000 if key in ("output_power", "max_power") else 1)
    if "output_power" not in result:
        raise ValueError("Missing PoE output")
    return result


class Monitor:
    def __init__(self):
        self.subscribers = Counter()
        self.samples = {}
        self.expires = {}
        self.priority = {}
        self.interval = MIN_INTERVAL
        self.next_read = 0
        self.last_source = ""

    def discard(self, source):
        self.samples.pop(source, None)
        self.expires.pop(source, None)

    def changed(self, port):
        self.discard(port)
        self.discard("system")
        if port in self.subscribers:
            self.priority[port] = None

    def remaining(self, source):
        return self.expires.get(source, 0) - monotonic()

    def subscribe(self, source):
        self.subscribers[source] += 1

        def unsubscribe():
            self.subscribers[source] -= 1
            if not self.subscribers[source]:
                del self.subscribers[source]
                self.discard(source)
                self.priority.pop(source, None)

        return unsubscribe

    async def poll(self, client, snapshot):
        for key in self.samples.keys() - snapshot.keys() - {"system", "dashboard", "schedules"}:
            self.discard(key)
        started = monotonic()
        if not self.subscribers or started < self.next_read:
            return
        sources = sorted(self.subscribers.keys() & (snapshot.keys() | {"system", "dashboard", "schedules"}))
        if not sources:
            return
        source = next((key for key in self.priority if key in sources), None)
        if source is None:
            source = next((key for key in sources if key > self.last_source), sources[0])
        self.priority.pop(source, None)
        self.last_source = source
        paths = {"system": "poe_cfg.lsp", "dashboard": "dashboard.lsp"}
        if source == "schedules":
            first = next(iter(client.inventory.values()))
            paths[source] = f"poe_port_cfg_modal.lsp?intfStr={first.index}"
        if source in paths:
            path = paths[source]
        else:
            path = f"poe_port_cfg_details.lsp?intfStr={client.inventory[source].index}"
        try:
            async with asyncio.timeout(4):
                page = await client.page(path)
            self.samples[source] = measurements(page, source)
        except (ClientError, TimeoutError, KeyError, ValueError) as exc:
            self.discard(source)
            self.next_read = monotonic() + BACKOFF
            _LOGGER.warning("Pausing optional PoE sampling for 15 minutes after %s: %s", source, exc)
        else:
            # Allow two full rotations, including polling intervals that do not divide 120.
            slot = self.interval * max(1, -(-MIN_INTERVAL // self.interval))
            self.expires[source] = started + 2 * slot * len(self.subscribers)
            self.next_read = started + MIN_INTERVAL - SCHEDULER_JITTER
