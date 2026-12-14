"""Button entities for sending individual stored infrared commands."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.infrared import InfraredEmitterConsumerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .commands import validate_command_record
from .const import (
    CONF_COMMANDS,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_NAME,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from .transmit import async_transmit_command


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one button for each command in the configured catalog."""
    devices = entry.options.get(CONF_DEVICES, {})
    if not isinstance(devices, dict):
        return

    buttons: list[EasyIRCommandButton] = []
    for device_id, device in devices.items():
        if not isinstance(device, dict):
            continue
        commands = device.get(CONF_COMMANDS, {})
        if not isinstance(commands, dict):
            continue
        for command_id, command in commands.items():
            if isinstance(command, dict):
                buttons.append(
                    EasyIRCommandButton(
                        entry, device_id, device, command_id, command
                    )
                )

    active_unique_ids = {button.unique_id for button in buttons}
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            entity.domain == Platform.BUTTON
            and entity.platform == DOMAIN
            and entity.unique_id not in active_unique_ids
        ):
            registry.async_remove(entity.entity_id)

    async_add_entities(buttons)


@callback
def async_remove_command_button(
    hass: HomeAssistant, entry_id: str, device_id: str, command_id: str
) -> None:
    """Remove a button entity from the registry when its catalog command is deleted."""
    unique_id = f"{entry_id}_{device_id}_{command_id}"
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(
        Platform.BUTTON, DOMAIN, unique_id
    ):
        registry.async_remove(entity_id)


class EasyIRCommandButton(InfraredEmitterConsumerEntity, ButtonEntity):
    """A button for sending one saved IR command."""

    _attr_has_entity_name = False
    _attr_should_poll = False

    def __init__(
        self,
        entry: ConfigEntry,
        device_id: str,
        device: dict[str, Any],
        command_id: str,
        command: dict[str, Any],
    ) -> None:
        self._entry = entry
        self._device_id = device_id
        self._command_id = command_id
        self._command = command
        self._infrared_emitter_entity_id = entry.options.get(
            CONF_EMITTER_ENTITY_ID, entry.data[CONF_EMITTER_ENTITY_ID]
        )
        remote_name = entry.options.get(CONF_NAME, entry.data[CONF_NAME])
        self._attr_name = (
            f"{device.get(CONF_NAME, device_id)} - "
            f"{command.get(CONF_NAME, command_id)}"
        )
        self._attr_unique_id = f"{entry.entry_id}_{device_id}_{command_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=remote_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    async def async_press(self) -> None:
        """Validate and send the stored command."""
        if not self.available:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="emitter_unavailable",
                translation_placeholders={
                    "entity_id": self._infrared_emitter_entity_id
                },
            )
        try:
            command = validate_command_record(self._command)
        except (KeyError, TypeError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_stored_command",
                translation_placeholders={
                    "command": self._command_id,
                    "error": str(err),
                },
            ) from err
        await async_transmit_command(
            self.hass, self._entry, self, command, self._command
        )
