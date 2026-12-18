"""Demand-driven PoE sampling within the normal polling transaction."""

import asyncio
import logging
from collections import Counter
from math import isfinite
from time import monotonic

from aiohttp import ClientError, ClientResponseError

_LOGGER = logging.getLogger(__name__)
MIN_INTERVAL = 120
SCHEDULER_JITTER = 1  # Home Assistant rounds scheduled refreshes to whole seconds.
BACKOFF = 900


def numeric(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if isfinite(number) else None


def measurements(page, source):
    cells = page.cells
    if source == "schedules":
        if not page.schedules:
            raise ValueError("Missing PoE schedules")
        return page.schedules
    if source == "dashboard":
        return {"sys_up_time": cells["sys_up_time"]}
    if source == "system":
        total = numeric(cells.get("total_power"))
        used = numeric(cells.get("consumed_power"))
        mode = page.values.get("power_mgmt_mode_sel")
        values = {
            "power_status": cells.get("power_status"),
            "management": {"static_pri": "Static", "dynamic_pri": "Dynamic"}.get(mode),
        }
        if total is not None and total > 0:
            values["total_power"] = total / 1000
        if used is not None and used >= 0:
            values["consumed_power"] = used / 1000
        if "total_power" in values and "consumed_power" in values:
            values["remaining"] = (total - used) / 1000
            values["utilization"] = round(100 * used / total, 2)
        if all(value is None for value in values.values()):
            raise ValueError("Missing PoE system data")
        return values
    if cells.get("interface") != source:
        raise ValueError("Wrong PoE detail interface")
    result = {"class_val": cells.get("class_val")}
    for key in ("output_voltage", "output_current", "temperature", "output_power", "max_power"):
        if key not in cells or (key == "max_power" and cells[key] == "Class"):
            continue
        number = numeric(cells[key])
        if number is None:
            continue
        result[key] = number / (1000 if key in ("output_power", "max_power") else 1)
    if all(value is None for value in result.values()):
        raise ValueError("Missing PoE measurements")
    return result


class Monitor:
    def __init__(self):
        self.subscribers = Counter()
        self.samples = {}
        self.expires = {}
        self.priority = {}
        self.interval = MIN_INTERVAL
        self.retry_after = {}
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
        sources = [key for key in sources if started >= self.retry_after.get(key, 0)]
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
        self.next_read = started + MIN_INTERVAL - SCHEDULER_JITTER
        try:
            async with asyncio.timeout(4):
                page = await client.page(path)
            self.samples[source] = measurements(page, source)
        except (ClientError, TimeoutError, KeyError, ValueError) as exc:
            self.discard(source)
            local = isinstance(exc, (ValueError, KeyError)) or (
                isinstance(exc, ClientResponseError) and exc.status in (404, 410)
            )
            if local:
                self.retry_after[source] = monotonic() + BACKOFF
            else:
                self.next_read = monotonic() + BACKOFF
            _LOGGER.warning("Pausing %s for 15 minutes: %s", source if local else "optional PoE sampling", exc)
        else:
            # Allow two full rotations, including polling intervals that do not divide 120.
            slot = self.interval * max(1, -(-MIN_INTERVAL // self.interval))
            self.expires[source] = started + 2 * slot * len(self.subscribers)
            self.retry_after.pop(source, None)
