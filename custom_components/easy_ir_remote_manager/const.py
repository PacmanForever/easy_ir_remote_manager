"""Constants for the Easy IR Remote Manager integration."""

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "easy_ir_remote_manager"
PLATFORMS: Final = (Platform.REMOTE, Platform.BUTTON)

CONF_NAME: Final = "name"
CONF_ENTITY_KEY: Final = "entity_key"
CONF_EMITTER_ENTITY_ID: Final = "emitter_entity_id"
CONF_DEVICES: Final = "devices"
CONF_COMMANDS: Final = "commands"
CONF_DEVICE_ID: Final = "device_id"
CONF_COMMAND_ID: Final = "command_id"
CONF_FORMAT: Final = "format"
CONF_PAYLOAD: Final = "payload"
CONF_MODULATION_HZ: Final = "modulation_hz"
CONF_CONNECTION_TYPE: Final = "connection_type"
CONF_REMOTE_EMITTER_ENTITY_ID: Final = "remote_emitter_entity_id"
CONF_PROXY_ACTION: Final = "proxy_action"

ENTRY_TITLE_PREFIX: Final = "Control IR"
MANUFACTURER: Final = "@pacmanforever"
MODEL: Final = "Easy IR Remote Manager"

CONNECTION_LOCAL: Final = "local"
CONNECTION_RHA: Final = "rha"
SERVICE_SEND_INFRARED: Final = "send_infrared"

FORMAT_PRONTO: Final = "pronto"
FORMAT_NEC: Final = "nec"
FORMAT_RAW: Final = "raw_timings"
FORMAT_TUYA_ZOSUNG: Final = "tuya_zosung"
COMMAND_FORMATS: Final = (
    FORMAT_PRONTO,
    FORMAT_NEC,
    FORMAT_RAW,
    FORMAT_TUYA_ZOSUNG,
)

DEFAULT_MODULATION_HZ: Final = 38_000
