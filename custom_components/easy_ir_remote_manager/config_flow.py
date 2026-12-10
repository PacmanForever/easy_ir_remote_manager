"""Config and options flows for Easy IR Remote Manager."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import infrared
from homeassistant.core import callback
from homeassistant.helpers import selector

from .commands import build_ir_command
from .const import (
    COMMAND_FORMATS,
    CONF_COMMANDS,
    CONF_COMMAND_ID,
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_ENTITY_KEY,
    CONF_FORMAT,
    CONF_MODULATION_HZ,
    CONF_NAME,
    CONF_PAYLOAD,
    DEFAULT_MODULATION_HZ,
    DOMAIN,
)

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def _valid_id(value: str) -> bool:
    return bool(_ID_PATTERN.fullmatch(value))


def _get_emitters(hass) -> list[str]:
    """Return entity IDs exposed as native Infrared emitters."""
    return sorted(infrared.async_get_emitters(hass))


def _entity_selector(entity_ids: list[str]) -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain="infrared",
            include_entities=entity_ids,
            multiple=False,
        )
    )


def _key_selector(options: list[str]) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _devices(entry: config_entries.ConfigEntry) -> dict[str, dict[str, Any]]:
    devices = entry.options.get(CONF_DEVICES, {})
    return devices if isinstance(devices, dict) else {}


class EasyIRRemoteManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up a logical remote."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Create a remote and bind it to an Infrared emitter."""
        emitters = _get_emitters(self.hass)
        if not emitters:
            return self.async_abort(reason="no_emitters")

        errors: dict[str, str] = {}
        if user_input is not None:
            entity_key = user_input[CONF_ENTITY_KEY].strip().lower()
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            if not _valid_id(entity_key):
                errors[CONF_ENTITY_KEY] = "invalid_id"
            if user_input[CONF_EMITTER_ENTITY_ID] not in emitters:
                errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
            if any(
                entry.data.get(CONF_ENTITY_KEY) == entity_key
                for entry in self._async_current_entries()
            ):
                errors[CONF_ENTITY_KEY] = "duplicate_id"
            if not errors:
                await self.async_set_unique_id(entity_key)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_ENTITY_KEY: entity_key,
                        CONF_EMITTER_ENTITY_ID: user_input[CONF_EMITTER_ENTITY_ID],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME): selector.TextSelector(),
                    vol.Required(CONF_ENTITY_KEY): selector.TextSelector(),
                    vol.Required(CONF_EMITTER_ENTITY_ID): _entity_selector(emitters),
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EasyIRRemoteManagerOptionsFlow:
        """Return the options flow."""
        return EasyIRRemoteManagerOptionsFlow(config_entry)


class EasyIRRemoteManagerOptionsFlow(config_entries.OptionsFlow):
    """Manage the remote settings and device/command catalog."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self.config_entry = config_entry
        self._device_id: str | None = None
        self._command_id: str | None = None
        self._command_format: str | None = None

    def _save(self, options: dict[str, Any]) -> config_entries.FlowResult:
        return self.async_create_entry(title="", data=options)

    async def async_step_init(
        self, _user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Show catalog management actions."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "edit_remote",
                "add_device",
                "edit_device",
                "delete_device",
                "add_command",
                "edit_command",
                "delete_command",
            ],
        )

    async def async_step_edit_remote(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Edit remote name and selected emitter."""
        emitters = sorted(
            set(_get_emitters(self.hass))
            | {self.config_entry.data[CONF_EMITTER_ENTITY_ID]}
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            if user_input[CONF_EMITTER_ENTITY_ID] not in emitters:
                errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
            if not errors:
                options = dict(self.config_entry.options)
                options[CONF_NAME] = name
                options[CONF_EMITTER_ENTITY_ID] = user_input[CONF_EMITTER_ENTITY_ID]
                return self._save(options)

        return self.async_show_form(
            step_id="edit_remote",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME,
                        default=self.config_entry.options.get(
                            CONF_NAME, self.config_entry.data[CONF_NAME]
                        ),
                    ): selector.TextSelector(),
                    vol.Required(
                        CONF_EMITTER_ENTITY_ID,
                        default=self.config_entry.options.get(
                            CONF_EMITTER_ENTITY_ID,
                            self.config_entry.data[CONF_EMITTER_ENTITY_ID],
                        ),
                    ): _entity_selector(emitters),
                }
            ),
            errors=errors,
        )

    async def async_step_add_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Add a device group."""
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip().lower()
            name = user_input[CONF_NAME].strip()
            if not _valid_id(device_id):
                errors[CONF_DEVICE_ID] = "invalid_id"
            elif device_id in _devices(self.config_entry):
                errors[CONF_DEVICE_ID] = "duplicate_id"
            if not name:
                errors[CONF_NAME] = "required"
            if not errors:
                devices = dict(_devices(self.config_entry))
                devices[device_id] = {
                    CONF_NAME: name,
                    CONF_COMMANDS: {},
                }
                options = dict(self.config_entry.options)
                options[CONF_DEVICES] = devices
                return self._save(options)
        return self.async_show_form(
            step_id="add_device",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): selector.TextSelector(),
                    vol.Required(CONF_NAME): selector.TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_edit_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group to edit."""
        devices = _devices(self.config_entry)
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_edit_device_name()
        if not devices:
            return self.async_abort(reason="no_devices")
        return self.async_show_form(
            step_id="edit_device",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE_ID): _key_selector(sorted(devices))}
            ),
        )

    async def async_step_edit_device_name(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Update a device group name."""
        assert self._device_id is not None
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                return self.async_show_form(
                    step_id="edit_device_name",
                    data_schema=self._device_name_schema(),
                    errors={CONF_NAME: "required"},
                )
            devices = dict(_devices(self.config_entry))
            devices[self._device_id] = {
                **devices[self._device_id],
                CONF_NAME: name,
            }
            options = dict(self.config_entry.options)
            options[CONF_DEVICES] = devices
            return self._save(options)
        return self.async_show_form(
            step_id="edit_device_name",
            data_schema=self._device_name_schema(),
        )

    def _device_name_schema(self) -> vol.Schema:
        assert self._device_id is not None
        return vol.Schema(
            {
                vol.Required(
                    CONF_NAME,
                    default=_devices(self.config_entry)[self._device_id][CONF_NAME],
                ): selector.TextSelector()
            }
        )

    async def async_step_delete_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group to remove."""
        devices = _devices(self.config_entry)
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_delete_device_confirm()
        if not devices:
            return self.async_abort(reason="no_devices")
        return self.async_show_form(
            step_id="delete_device",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE_ID): _key_selector(sorted(devices))}
            ),
        )

    async def async_step_delete_device_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Confirm removal of a device and its commands."""
        assert self._device_id is not None
        if user_input is not None:
            devices = dict(_devices(self.config_entry))
            if user_input.get("confirm"):
                devices.pop(self._device_id, None)
            options = dict(self.config_entry.options)
            options[CONF_DEVICES] = devices
            return self._save(options)
        return self.async_show_form(
            step_id="delete_device_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required("confirm", default=False): selector.BooleanSelector()
                }
            ),
        )

    async def async_step_add_command(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group for the new command."""
        devices = _devices(self.config_entry)
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_add_command_details()
        if not devices:
            return self.async_abort(reason="no_devices")
        return self.async_show_form(
            step_id="add_command",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE_ID): _key_selector(sorted(devices))}
            ),
        )

    async def async_step_add_command_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Collect and validate a command."""
        assert self._device_id is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            command_id = user_input[CONF_COMMAND_ID].strip().lower()
            if not _valid_id(command_id):
                errors[CONF_COMMAND_ID] = "invalid_id"
            elif command_id in _devices(self.config_entry)[self._device_id][
                CONF_COMMANDS
            ]:
                errors[CONF_COMMAND_ID] = "duplicate_id"
            if not user_input[CONF_NAME].strip():
                errors[CONF_NAME] = "required"
            if not errors:
                self._command_id = command_id
                self._command_format = user_input[CONF_FORMAT]
                self._pending_command = dict(user_input)
                return await self.async_step_command_payload()
        return self.async_show_form(
            step_id="add_command_details",
            data_schema=self._command_identity_schema(),
            errors=errors,
        )

    def _command_identity_schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_COMMAND_ID): selector.TextSelector(),
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_FORMAT): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(COMMAND_FORMATS),
                        mode=selector.SelectSelectorMode.DROPDOWN,
                        translation_key="command_format",
                    )
                ),
            }
        )

    async def async_step_edit_command(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group containing the command to edit."""
        devices = _devices(self.config_entry)
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_edit_command_select()
        devices_with_commands = [
            device_id
            for device_id, device in devices.items()
            if device.get(CONF_COMMANDS)
        ]
        if not devices_with_commands:
            return self.async_abort(reason="no_commands")
        return self.async_show_form(
            step_id="edit_command",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): _key_selector(
                        sorted(devices_with_commands)
                    )
                }
            ),
        )

    async def async_step_edit_command_select(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select an existing command to edit."""
        assert self._device_id is not None
        commands = _devices(self.config_entry)[self._device_id][CONF_COMMANDS]
        if user_input is not None:
            self._command_id = user_input[CONF_COMMAND_ID]
            return await self.async_step_edit_command_details()
        return self.async_show_form(
            step_id="edit_command_select",
            data_schema=vol.Schema(
                {vol.Required(CONF_COMMAND_ID): _key_selector(sorted(commands))}
            ),
        )

    async def async_step_edit_command_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Update an existing command."""
        assert self._device_id is not None
        assert self._command_id is not None
        command = _devices(self.config_entry)[self._device_id][CONF_COMMANDS][
            self._command_id
        ]
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_NAME].strip():
                errors[CONF_NAME] = "required"
            if not errors:
                self._pending_command = dict(user_input)
                self._pending_command[CONF_COMMAND_ID] = self._command_id
                return await self.async_step_command_payload(existing=True)
        return self.async_show_form(
            step_id="edit_command_details",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=command[CONF_NAME]
                    ): selector.TextSelector(),
                    vol.Required(
                        CONF_FORMAT, default=command[CONF_FORMAT]
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(COMMAND_FORMATS),
                            mode=selector.SelectSelectorMode.DROPDOWN,
                            translation_key="command_format",
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_command_payload(
        self,
        user_input: dict[str, Any] | None = None,
        *,
        existing: bool = False,
    ) -> config_entries.FlowResult:
        """Collect signal data and save the command."""
        assert self._device_id is not None
        pending = self._pending_command
        errors: dict[str, str] = {}
        if user_input is not None:
            payload = user_input[CONF_PAYLOAD].strip()
            modulation = user_input.get(CONF_MODULATION_HZ)
            try:
                build_ir_command(self._command_format or pending[CONF_FORMAT], payload, modulation)
            except (TypeError, ValueError, KeyError) as err:
                errors["base"] = "invalid_command"
                self._validation_error = str(err)
            if not errors:
                command_id = self._command_id
                assert command_id is not None
                devices = dict(_devices(self.config_entry))
                device = dict(devices[self._device_id])
                commands = dict(device[CONF_COMMANDS])
                commands[command_id] = {
                    CONF_NAME: pending[CONF_NAME].strip(),
                    CONF_FORMAT: self._command_format or pending[CONF_FORMAT],
                    CONF_PAYLOAD: payload,
                    CONF_MODULATION_HZ: modulation,
                }
                device[CONF_COMMANDS] = commands
                devices[self._device_id] = device
                options = dict(self.config_entry.options)
                options[CONF_DEVICES] = devices
                self._validation_error = ""
                return self._save(options)

        default_payload = ""
        default_modulation = DEFAULT_MODULATION_HZ
        format_value = self._command_format or pending.get(CONF_FORMAT)
        if existing and self._device_id in _devices(self.config_entry):
            current = _devices(self.config_entry)[self._device_id][CONF_COMMANDS].get(
                self._command_id, {}
            )
            default_payload = current.get(CONF_PAYLOAD, "")
            default_modulation = current.get(
                CONF_MODULATION_HZ, DEFAULT_MODULATION_HZ
            ) or DEFAULT_MODULATION_HZ
        if format_value == "pronto":
            default_modulation = None
        schema_fields: dict[Any, Any] = {
            vol.Required(CONF_PAYLOAD, default=default_payload): selector.TextSelector(
                selector.TextSelectorConfig(multiline=True)
            ),
            vol.Optional(
                CONF_MODULATION_HZ,
                default=default_modulation,
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=1_000_000, mode=selector.NumberSelectorMode.BOX
                )
            ),
        }
        return self.async_show_form(
            step_id="command_payload",
            data_schema=vol.Schema(schema_fields),
            errors=errors,
            description_placeholders={
                "validation_error": getattr(self, "_validation_error", "")
            },
        )

    async def async_step_delete_command(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group for command deletion."""
        devices_with_commands = [
            device_id
            for device_id, device in _devices(self.config_entry).items()
            if device.get(CONF_COMMANDS)
        ]
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_delete_command_select()
        if not devices_with_commands:
            return self.async_abort(reason="no_commands")
        return self.async_show_form(
            step_id="delete_command",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): _key_selector(
                        sorted(devices_with_commands)
                    )
                }
            ),
        )

    async def async_step_delete_command_select(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a command to delete."""
        assert self._device_id is not None
        commands = _devices(self.config_entry)[self._device_id][CONF_COMMANDS]
        if user_input is not None:
            self._command_id = user_input[CONF_COMMAND_ID]
            return await self.async_step_delete_command_confirm()
        return self.async_show_form(
            step_id="delete_command_select",
            data_schema=vol.Schema(
                {vol.Required(CONF_COMMAND_ID): _key_selector(sorted(commands))}
            ),
        )

    async def async_step_delete_command_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Confirm removal of a command."""
        assert self._device_id is not None
        assert self._command_id is not None
        if user_input is not None:
            devices = dict(_devices(self.config_entry))
            device = dict(devices[self._device_id])
            commands = dict(device[CONF_COMMANDS])
            if user_input.get("confirm"):
                commands.pop(self._command_id, None)
            device[CONF_COMMANDS] = commands
            devices[self._device_id] = device
            options = dict(self.config_entry.options)
            options[CONF_DEVICES] = devices
            return self._save(options)
        return self.async_show_form(
            step_id="delete_command_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required("confirm", default=False): selector.BooleanSelector()
                }
            ),
        )


ConfigFlow = EasyIRRemoteManagerConfigFlow
