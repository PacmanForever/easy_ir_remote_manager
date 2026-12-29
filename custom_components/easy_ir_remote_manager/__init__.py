"""Easy IR Remote Manager integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components import infrared
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .commands import validate_command_record
from .const import (
    CONF_NAME,
    CONF_REMOTE_EMITTER_ENTITY_ID,
    DOMAIN,
    ENTRY_TITLE_PREFIX,
    PLATFORMS,
    SERVICE_SEND_INFRARED,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the action used by a remote Home Assistant instance."""

    async def async_send_infrared(call: ServiceCall) -> None:
        try:
            command = validate_command_record(call.data["command"])
        except (KeyError, TypeError, ValueError) as err:
            raise HomeAssistantError(f"Invalid infrared command: {err}") from err
        await infrared.async_send_command(
            hass, call.data[CONF_REMOTE_EMITTER_ENTITY_ID], command, context=call.context
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_INFRARED,
        async_send_infrared,
        schema=vol.Schema(
            {
                vol.Required(CONF_REMOTE_EMITTER_ENTITY_ID): str,
                vol.Required("command"): dict,
            }
        ),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a configured infrared remote."""
    name = entry.options.get(CONF_NAME, entry.data[CONF_NAME])
    title = f"{ENTRY_TITLE_PREFIX} · {name}"
    if entry.title != title:
        hass.config_entries.async_update_entry(entry, title=title)

    hass.data.setdefault(DOMAIN, {})
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Hide the remote entity from device controls by default."""
    if entry.version == 1 and entry.minor_version < 1:
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id(
            Platform.REMOTE, DOMAIN, entry.entry_id
        )
        if entity_id is not None:
            entity = registry.async_get(entity_id)
            if entity is not None and entity.hidden_by is None:
                registry.async_update_entity(
                    entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
                )
        hass.config_entries.async_update_entry(entry, minor_version=1)

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the remote when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a configured infrared remote."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
