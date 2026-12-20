"""Constants for Hpe1820 integration."""

CONF_SYSTEM_IP = "system_ip"
CONF_SYSTEM_SN = "system_serial_number"
CONF_SCAN_INTERVAL = "scan_interval"
DOMAIN = "hpe1820"
KEY_DEVICE = "device"
KEY_COORDINATOR = "coordinator"
KEY_UNSUBSCRIBER = "options_unsubscriber"
# Defines the default scan interval in seconds.
SCAN_INTERVAL_DEFAULT = 120
SCAN_INTERVAL_MIN = 30


def safe_interval(value):
    """Apply the polling floor to options saved before validation was added."""
    if isinstance(value, bool) or not isinstance(value, int):
        return SCAN_INTERVAL_DEFAULT
    return max(SCAN_INTERVAL_MIN, value)


CONF_PROFILE = "monitoring_profile"
PROFILES = {"Conservative": 120, "Balanced": 60, "Responsive": 30}
DEFAULT_PROFILE = "Conservative"
