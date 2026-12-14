"""Remote platform for Easy IR Remote Manager."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.infrared import (
    InfraredEmitterConsumerEntity,
    InfraredCommand,
)
from homeassistant.components.remote import (
    ATTR_DEVICE,
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    RemoteEntity,
    RemoteEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .commands import validate_command_record
from .const import (
    CONF_COMMANDS,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_ENTITY_KEY,
    CONF_NAME,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)

from .transmit import async_transmit_command
from .button import async_remove_command_button


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the configured remote entity."""
    async_add_entities([EasyIRRemoteManagerRemote(entry)])


class EasyIRRemoteManagerRemote(InfraredEmitterConsumerEntity, RemoteEntity):
    """A named remote that sends stored commands through a native emitter."""

    _attr_has_entity_name = False
    _attr_translation_key = "remote"
    _attr_should_poll = False
    _attr_is_on = True
    _attr_supported_features = RemoteEntityFeature.DELETE_COMMAND

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._infrared_emitter_entity_id = entry.options.get(
            CONF_EMITTER_ENTITY_ID, entry.data[CONF_EMITTER_ENTITY_ID]
        )
        self._remote_name = entry.options.get(CONF_NAME, entry.data[CONF_NAME])
        self._entity_key = entry.data.get(CONF_ENTITY_KEY)
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._remote_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    @property
    def suggested_object_id(self) -> str | None:
        """Preserve the suggested entity ID for previously configured remotes."""
        return self._entity_key

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose stable catalog keys for use with remote actions."""
        devices = self._entry.options.get(CONF_DEVICES, {})
        return {
            "catalog": {
                device_id: {
                    CONF_NAME: device[CONF_NAME],
                    CONF_COMMANDS: {
                        command_id: command[CONF_NAME]
                        for command_id, command in device.get(CONF_COMMANDS, {}).items()
                    },
                }
                for device_id, device in devices.items()
            }
        }

    async def async_send_command(
        self, command: Iterable[str], **kwargs: Any
    ) -> None:
        """Resolve named commands and transmit them through Infrared."""
        if not self.available:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="emitter_unavailable",
                translation_placeholders={
                    "entity_id": self._infrared_emitter_entity_id
                },
            )

        command_ids = list(command)
        device_id = kwargs.get(ATTR_DEVICE)
        if not device_id:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_required",
            )
        devices = self._entry.options.get(CONF_DEVICES, {})
        device = devices.get(device_id) if isinstance(devices, dict) else None
        if device is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"device": str(device_id)},
            )

        records = device.get(CONF_COMMANDS, {})
        commands: list[tuple[InfraredCommand, dict[str, Any]]] = []
        for command_id in command_ids:
            record = records.get(command_id)
            if record is None:
                matching_records = [
                    item
                    for item in records.values()
                    if (
                        isinstance(command_id, str)
                        and isinstance(item, dict)
                        and isinstance(item.get(CONF_NAME), str)
                        and item[CONF_NAME].casefold() == command_id.casefold()
                    )
                ]
                if len(matching_records) == 1:
                    record = matching_records[0]
                elif len(matching_records) > 1:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="command_name_ambiguous",
                        translation_placeholders={
                            "command": str(command_id),
                            "device": str(device_id),
                        },
                    )
            if record is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="command_not_found",
                    translation_placeholders={
                        "command": str(command_id),
                        "device": str(device_id),
                    },
                )
            try:
                commands.append((validate_command_record(record), record))
            except (TypeError, ValueError, KeyError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_stored_command",
                    translation_placeholders={
                        "command": str(command_id),
                        "error": str(err),
                    },
                ) from err

        try:
            repeats = int(kwargs.get(ATTR_NUM_REPEATS, 1))
            delay = float(kwargs.get(ATTR_DELAY_SECS, 0))
        except (TypeError, ValueError) as err:
            raise HomeAssistantError("Repeat count and delay must be numeric") from err
        if repeats < 1 or delay < 0:
            raise HomeAssistantError("Repeat count must be positive and delay nonnegative")

        sent = False
        for _ in range(repeats):
            for command, record in commands:
                if sent and delay:
                    await asyncio.sleep(delay)
                await async_transmit_command(
                    self.hass, self._entry, self, command, record
                )
                sent = True

    async def async_delete_command(
        self, command: Iterable[str], **kwargs: Any
    ) -> None:
        """Remove named commands requested through remote.delete_command."""
        device_id = kwargs.get(ATTR_DEVICE)
        command_ids = list(command)
        devices = self._entry.options.get(CONF_DEVICES, {})
        device = devices.get(device_id) if isinstance(devices, dict) else None
        if device is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"device": str(device_id)},
            )
        commands = dict(device.get(CONF_COMMANDS, {}))
        missing = [command_id for command_id in command_ids if command_id not in commands]
        if missing:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_not_found",
                translation_placeholders={
                    "command": ", ".join(str(item) for item in missing),
                    "device": str(device_id),
                },
            )
        for command_id in command_ids:
            commands.pop(command_id)
            async_remove_command_button(
                self.hass, self._entry.entry_id, device_id, command_id
            )
        updated_device = {**device, CONF_COMMANDS: commands}
        updated_devices = {**devices, device_id: updated_device}
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_DEVICES: updated_devices},
        )
