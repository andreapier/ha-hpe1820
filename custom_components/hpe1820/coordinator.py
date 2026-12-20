import logging
from datetime import timedelta
from typing import Any, Dict, Optional

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .devices import Hpe1820Device

_LOGGER = logging.getLogger(__name__)


class Hpe1820Coordinator(DataUpdateCoordinator):
    def __init__(
        self, hass: HomeAssistant, device: Hpe1820Device, scan_interval: int, *, config_entry: ConfigEntry
    ) -> None:
        self._device = device
        device.monitor.interval = scan_interval
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )

    @callback
    def publish_ports(self, snapshot):
        """Notify listeners without moving the next scheduled poll."""
        self.data = snapshot
        self.async_update_listeners()

    async def _async_update_data(self) -> Optional[Dict[str, Any]]:
        """Update device data asynchronously.

        Returns:
            A dictionary containing the updated data.

        Raises:
            InvalidToken: When the token used for the connection is invalid.
            UpdateFailed: When there's an error in updating the data.
        """

        return await self._device.update()
