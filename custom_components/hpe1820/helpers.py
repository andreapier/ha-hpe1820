from homeassistant.const import Platform
from homeassistant.util import slugify

from .const import DOMAIN


def generate_entity_id(serial_number: str, port_name: str) -> str:
    """Generate a switch entity ID from the device serial number and port name."""
    if port_name is None or not port_name or port_name.isspace():
        raise ValueError("name is mandatory")

    entity_name = slugify(f"{serial_number}_{port_name}")
    return f"{Platform.SWITCH}.{DOMAIN}_{entity_name}"
