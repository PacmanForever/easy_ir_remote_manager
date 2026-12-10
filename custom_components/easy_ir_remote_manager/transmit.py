"""Transmit validated commands through configured infrared emitters."""

from __future__ import annotations

from typing import Any

from homeassistant.components.infrared import (
    InfraredCommand,
    InfraredEmitterConsumerEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_CONNECTION_TYPE,
    CONF_EMITTER_ENTITY_ID,
    CONF_PROXY_ACTION,
    CONF_REMOTE_EMITTER_ENTITY_ID,
    CONNECTION_RHA,
    DOMAIN,
)


async def async_transmit_command(
    hass: HomeAssistant,
    entry: ConfigEntry,
    entity: InfraredEmitterConsumerEntity,
    command: InfraredCommand,
    record: dict[str, Any],
) -> None:
    """Send a command locally or through a Remote Home Assistant proxy."""
    if entry.data.get(CONF_CONNECTION_TYPE) == CONNECTION_RHA:
        await hass.services.async_call(
            DOMAIN,
            entry.options.get(CONF_PROXY_ACTION, entry.data[CONF_PROXY_ACTION]),
            {
                CONF_REMOTE_EMITTER_ENTITY_ID: entry.options.get(
                    CONF_REMOTE_EMITTER_ENTITY_ID,
                    entry.data[CONF_REMOTE_EMITTER_ENTITY_ID],
                ),
                "command": record,
            },
            blocking=True,
            context=entity._context,
        )
        return

    await entity._send_command(command)
