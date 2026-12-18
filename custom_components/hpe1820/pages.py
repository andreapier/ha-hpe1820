"""Decode the firmware's rendered PoE pages without executing JavaScript."""

import ast
import re
from dataclasses import dataclass
from html.parser import HTMLParser


@dataclass(frozen=True)
class Port:
    index: str
    name: str
    enabled: bool
    priority: str
    schedule: str
    high_power: bool
    detection: str
    limit_mw: int | None
    delivering: bool


def ports(text: str) -> dict[str, Port]:
    match = re.search(r"\baDataSet\s*=\s*(\[.*?\])\s*;\s*var\s+aColumns", text, re.S)
    if not match:
        raise ValueError("Missing PoE table")
    try:
        rows = ast.literal_eval(match[1])
    except SyntaxError as exc:
        raise ValueError("Malformed PoE table") from exc
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty PoE table")
    result: dict[str, Port] = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 11 or not all(isinstance(v, str) for v in row):
            raise ValueError("Unexpected PoE row")
        checkbox, name, admin, priority, schedule, high, detection, kind, status, _, limit = row
        index = re.search(r'\bvalue="([1-9][0-9]*)"', checkbox)
        if not index or not name or name in result or any(p.index == index[1] for p in result.values()):
            raise ValueError("Invalid PoE interface")
        if admin not in ("Enabled", "Disabled") or high not in ("Enabled", "Disabled"):
            raise ValueError("Unknown PoE mode")
        result[name] = Port(
            index[1],
            name,
            admin == "Enabled",
            priority,
            schedule,
            high == "Enabled",
            detection,
            int(limit) if kind == "User" else None,
            status == "Delivering Power",
        )
    return result


class Page(HTMLParser):
    """Collect named cells, checked controls and schedule choices."""

    def __init__(self, text):
        super().__init__()
        self.values = {}
        self.cells = {}
        self.schedules = {}
        self._cell = self._select = self._option = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        name = (a.get("name") or "").removesuffix("[]")
        value = a.get("value", "")
        if tag == "td":
            self._cell = a.get("id")
        elif tag == "select":
            self._select = name
        elif tag == "option" and self._select:
            self._option = value
            if "selected" in a:
                self._record(self._select, value)
        elif tag == "input" and name:
            if "checked" in a or (a.get("type") == "hidden" and name in ("intfStr", "power_limit")):
                self._record(name, value)
            if name == "sys_name":
                self.cells[name] = value

    def _record(self, name, value):
        if name in self.values:
            raise ValueError("Ambiguous switch form")
        self.values[name] = value

    def handle_data(self, data):
        if self._cell and data.strip():
            self.cells[self._cell] = data.strip()
        if self._select == "schedule_sel" and self._option and data.strip():
            self.schedules[data.strip()] = self._option

    def handle_endtag(self, tag):
        if tag == "td":
            self._cell = None
        elif tag == "select":
            self._select = None
        elif tag == "option":
            self._option = None

    def configuration(self, index):
        fields = {
            "admin_mode_sel",
            "priority_sel",
            "high_power_mode_sel",
            "power_detect_type_sel",
            "power_limit_type_sel",
            "schedule_sel",
            "power_limit",
            "intfStr",
        }
        if self.values.get("intfStr") != index or not all(self.values.get(k) for k in fields):
            raise ValueError("Incomplete or mismatched PoE port form")
        choices = {
            "admin_mode_sel": {"enabled", "disabled"},
            "priority_sel": {"critical", "high", "low"},
            "high_power_mode_sel": {"disable", "dot3at"},
            "power_detect_type_sel": {"4pt_dot3af", "4pt_dot3af_leg"},
            "power_limit_type_sel": {"user", "dot3af"},
            "schedule_sel": set(self.schedules.values()),
        }
        if any(self.values[key] not in allowed for key, allowed in choices.items()):
            raise ValueError("Unrecognized PoE form choice")
        if not self.values["power_limit"].isdigit():
            raise ValueError("Invalid PoE power limit")
        return {key: self.values[key] for key in fields}
