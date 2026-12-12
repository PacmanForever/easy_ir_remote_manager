"""Config and options flows for Easy IR Remote Manager."""

from __future__ import annotations

from collections import Counter
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import infrared
from homeassistant.core import callback, valid_entity_id
from homeassistant.helpers import entity_registry as er, selector
from homeassistant.util import slugify

from .commands import build_ir_command, detect_command_format
from .button import async_remove_command_button
from .const import (
    COMMAND_FORMATS,
    CONF_COMMANDS,
    CONF_COMMAND_ID,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_FORMAT,
    CONF_MODULATION_HZ,
    CONF_NAME,
    CONF_PAYLOAD,
    CONF_PROXY_ACTION,
    CONF_REMOTE_EMITTER_ENTITY_ID,
    CONNECTION_LOCAL,
    CONNECTION_RHA,
    DEFAULT_MODULATION_HZ,
    DOMAIN,
    ENTRY_TITLE_PREFIX,
    FORMAT_PRONTO,
    SERVICE_SEND_INFRARED,
)


def _new_key(name: str, existing: dict, fallback: str) -> str:
    """Generate a stable, unique key without asking the user for one."""
    base = slugify(name) or fallback
    key = base
    suffix = 2
    while key in existing:
        key = f"{base}_{suffix}"
        suffix += 1
    return key


def _get_emitters(hass) -> list[str]:
    """Return entity IDs exposed as native Infrared emitters."""
    return sorted(infrared.async_get_emitters(hass))


def _remote_entry_for_emitter(hass, entity_id: str, registry_entry):
    """Find which Remote Home Assistant connection created a mirrored entity."""
    if registry_entry.config_entry_id:
        remote_entry = hass.config_entries.async_get_entry(
            registry_entry.config_entry_id
        )
        if remote_entry is not None and remote_entry.domain == "remote_homeassistant":
            return remote_entry

    unique_id_suffix = f"_{entity_id}".lower()
    matches = [
        entry
        for entry in hass.config_entries.async_entries("remote_homeassistant")
        if entry.unique_id
        and registry_entry.unique_id.lower()
        == f"{entry.unique_id[:16]}{unique_id_suffix}".lower()
    ]
    return matches[0] if len(matches) == 1 else None


def _get_remote_emitters(hass) -> dict[str, str]:
    """Map mirrored infrared emitter IDs to their original remote IDs."""
    registry = er.async_get(hass)
    emitters: dict[str, str] = {}
    for state in hass.states.async_all("infrared"):
        if state.attributes.get("device_class") != "emitter":
            continue
        registry_entry = registry.async_get(state.entity_id)
        if (
            registry_entry is None
            or registry_entry.platform != "remote_homeassistant"
        ):
            continue
        remote_entry = _remote_entry_for_emitter(
            hass, state.entity_id, registry_entry
        )
        if remote_entry is None:
            continue

        prefix = str(remote_entry.options.get("entity_prefix") or "").lower()
        domain, object_id = state.entity_id.split(".", 1)
        if prefix:
            if not object_id.startswith(prefix):
                continue
            object_id = object_id[len(prefix) :]
        original_entity_id = f"{domain}.{object_id}"
        if valid_entity_id(original_entity_id):
            emitters[state.entity_id] = original_entity_id
    return dict(sorted(emitters.items()))


def _entity_selector(entity_ids: list[str]) -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain="infrared",
            include_entities=entity_ids,
            multiple=False,
        )
    )


def _remote_emitter_selector(
    hass, emitters: dict[str, str]
) -> selector.SelectSelector:
    """Select a mirrored emitter and show its derived original entity ID."""
    registry = er.async_get(hass)
    options = []
    for mirrored_id, original_id in sorted(emitters.items()):
        state = hass.states.get(mirrored_id)
        name = (
            state.attributes.get("friendly_name", mirrored_id)
            if state is not None
            else mirrored_id
        )
        registry_entry = registry.async_get(mirrored_id)
        remote_entry = (
            _remote_entry_for_emitter(hass, mirrored_id, registry_entry)
            if registry_entry is not None
            else None
        )
        connection_name = remote_entry.title if remote_entry is not None else ""
        prefix = (
            str(remote_entry.options.get("entity_prefix") or "")
            if remote_entry is not None
            else ""
        )
        source = ", ".join(part for part in (connection_name, prefix) if part)
        options.append(
            selector.SelectOptionDict(
                value=mirrored_id,
                label=(
                    f"{name} ({original_id}) - {source}"
                    if source
                    else f"{name} ({original_id})"
                ),
            )
        )
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _key_selector(options: dict[str, dict[str, Any]]) -> selector.SelectSelector:
    counts = Counter(record[CONF_NAME] for record in options.values())
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(
                    value=key,
                    label=(
                        f"{record[CONF_NAME]} ({key})"
                        if counts[record[CONF_NAME]] > 1
                        else record[CONF_NAME]
                    ),
                )
                for key, record in sorted(options.items())
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _valid_proxy(hass, action: str) -> bool:
    """Check that the configured action is an available prefixed proxy."""
    prefix = f"{DOMAIN}."
    return (
        action.startswith(prefix)
        and action.endswith(SERVICE_SEND_INFRARED)
        and action != f"{prefix}{SERVICE_SEND_INFRARED}"
        and hass.services.has_service(DOMAIN, action.removeprefix(prefix))
    )


def _proxy_action_selector(hass, current_action: str | None = None):
    """Select an available prefixed proxy action."""
    prefix = f"{DOMAIN}."
    actions = sorted(
        f"{prefix}{service}"
        for service in hass.services.async_services().get(DOMAIN, {})
        if _valid_proxy(hass, f"{prefix}{service}")
    )
    if current_action is not None:
        current = f"{prefix}{current_action}"
        if current not in actions:
            actions.append(current)
            actions.sort()
    if not actions:
        return selector.TextSelector()
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=actions,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _command_identity_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME): selector.TextSelector(),
        }
    )


def _payload_schema(
    payload: str = "",
    modulation: int | None = None,
    *,
    include_format: bool = False,
) -> vol.Schema:
    if modulation is None:
        modulation = DEFAULT_MODULATION_HZ
    fields = {
        vol.Required(CONF_PAYLOAD, default=payload): selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)
        ),
        vol.Optional(CONF_MODULATION_HZ, default=modulation): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=1_000_000, mode=selector.NumberSelectorMode.BOX
            )
        ),
    }
    if include_format:
        fields[vol.Required(CONF_FORMAT)] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(COMMAND_FORMATS),
                mode=selector.SelectSelectorMode.DROPDOWN,
                translation_key="command_format",
            )
        )
    return vol.Schema(fields)


def _devices(entry: config_entries.ConfigEntry) -> dict[str, dict[str, Any]]:
    devices = entry.options.get(CONF_DEVICES, {})
    return devices if isinstance(devices, dict) else {}


class EasyIRRemoteManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up a logical remote."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._devices: dict[str, dict[str, Any]] = {}
        self._device_id: str | None = None
        self._pending_command: dict[str, Any] = {}
        self._validation_error = ""
        self._format_detection_failed = False

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Choose how to reach the emitter."""
        return self.async_show_menu(step_id="user", menu_options=["local", "rha"])

    async def async_step_local(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Configure a native local emitter."""
        emitters = _get_emitters(self.hass)
        if not emitters:
            return self.async_abort(reason="no_emitters")
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            if user_input[CONF_EMITTER_ENTITY_ID] not in emitters:
                errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
            if not errors:
                self._data = {
                    CONF_NAME: name,
                    CONF_CONNECTION_TYPE: CONNECTION_LOCAL,
                    CONF_EMITTER_ENTITY_ID: user_input[CONF_EMITTER_ENTITY_ID],
                }
                return await self.async_step_catalog()
        return self.async_show_form(
            step_id="local",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME): selector.TextSelector(),
                    vol.Required(CONF_EMITTER_ENTITY_ID): _entity_selector(emitters),
                }
            ),
            errors=errors,
        )

    async def async_step_rha(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Explain the setup required on both Home Assistant instances."""
        if user_input is not None:
            return await self.async_step_rha_details()
        return self.async_show_form(step_id="rha", data_schema=vol.Schema({}))

    async def async_step_rha_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Configure an emitter mirrored through Remote Home Assistant."""
        remote_emitters = _get_remote_emitters(self.hass)
        if not remote_emitters:
            return self.async_abort(reason="no_remote_emitters")
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            mirrored_id = user_input[CONF_EMITTER_ENTITY_ID]
            remote_id = remote_emitters.get(mirrored_id)
            action = user_input[CONF_PROXY_ACTION].strip().lower()
            if not name:
                errors[CONF_NAME] = "required"
            if remote_id is None:
                errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
            if not _valid_proxy(self.hass, action):
                errors[CONF_PROXY_ACTION] = "invalid_proxy"
            if not errors:
                self._data = {
                    CONF_NAME: name,
                    CONF_CONNECTION_TYPE: CONNECTION_RHA,
                    CONF_EMITTER_ENTITY_ID: mirrored_id,
                    CONF_REMOTE_EMITTER_ENTITY_ID: remote_id,
                    CONF_PROXY_ACTION: action.removeprefix(f"{DOMAIN}."),
                }
                return await self.async_step_catalog()
        return self.async_show_form(
            step_id="rha_details",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME): selector.TextSelector(),
                    vol.Required(
                        CONF_EMITTER_ENTITY_ID
                    ): _remote_emitter_selector(self.hass, remote_emitters),
                    vol.Required(CONF_PROXY_ACTION): _proxy_action_selector(self.hass),
                }
            ),
            errors=errors,
        )

    async def async_step_catalog(self, user_input=None) -> config_entries.FlowResult:
        """Offer catalog creation or finish without a catalog."""
        options = ["initial_device"]
        if self._devices:
            options.append("initial_command")
        options.append("finish")
        return self.async_show_menu(step_id="catalog", menu_options=options)

    async def async_step_initial_device(
        self, user_input=None
    ) -> config_entries.FlowResult:
        """Add a group during initial setup."""
        errors = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            else:
                key = _new_key(name, self._devices, "device")
                self._devices[key] = {CONF_NAME: name, CONF_COMMANDS: {}}
                self._device_id = key
                return await self.async_step_catalog()
        return self.async_show_form(
            step_id="initial_device",
            data_schema=vol.Schema({vol.Required(CONF_NAME): selector.TextSelector()}),
            errors=errors,
        )

    async def async_step_initial_command(
        self, user_input=None
    ) -> config_entries.FlowResult:
        """Select a group for an initial command."""
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_initial_command_details()
        return self.async_show_form(
            step_id="initial_command",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE_ID): _key_selector(self._devices)}
            ),
        )

    async def async_step_initial_command_details(
        self, user_input=None
    ) -> config_entries.FlowResult:
        """Collect the name of an initial command."""
        errors = {}
        if user_input is not None:
            if not user_input[CONF_NAME].strip():
                errors[CONF_NAME] = "required"
            else:
                self._pending_command = dict(user_input)
                self._format_detection_failed = False
                return await self.async_step_initial_payload()
        return self.async_show_form(
            step_id="initial_command_details",
            data_schema=_command_identity_schema(),
            errors=errors,
        )

    async def async_step_initial_payload(
        self, user_input=None
    ) -> config_entries.FlowResult:
        """Validate and save an initial command."""
        errors = {}
        if user_input is not None:
            payload = user_input[CONF_PAYLOAD].strip()
            modulation = user_input.get(CONF_MODULATION_HZ)
            command_format = user_input.get(CONF_FORMAT)
            try:
                if command_format is None:
                    command_format = detect_command_format(payload, modulation)
                else:
                    build_ir_command(command_format, payload, modulation)
            except (TypeError, ValueError, KeyError) as err:
                errors["base"] = (
                    "invalid_command"
                    if CONF_FORMAT in user_input
                    else "format_not_detected"
                )
                self._validation_error = str(err)
                self._format_detection_failed = True
            else:
                assert self._device_id is not None
                commands = self._devices[self._device_id][CONF_COMMANDS]
                name = self._pending_command[CONF_NAME].strip()
                commands[_new_key(name, commands, "command")] = {
                    CONF_NAME: name,
                    CONF_FORMAT: command_format,
                    CONF_PAYLOAD: payload,
                    CONF_MODULATION_HZ: (
                        None if command_format == FORMAT_PRONTO else modulation
                    ),
                }
                self._validation_error = ""
                self._format_detection_failed = False
                return await self.async_step_catalog()
        return self.async_show_form(
            step_id="initial_payload",
            data_schema=_payload_schema(
                payload=user_input.get(CONF_PAYLOAD, "") if user_input else "",
                modulation=(
                    user_input.get(CONF_MODULATION_HZ)
                    if user_input
                    else None
                ),
                include_format=self._format_detection_failed,
            ),
            errors=errors,
            description_placeholders={"validation_error": self._validation_error},
        )

    async def async_step_finish(self, user_input=None) -> config_entries.FlowResult:
        """Create the remote and its initial catalog."""
        return self.async_create_entry(
            title=f"{ENTRY_TITLE_PREFIX} · {self._data[CONF_NAME]}",
            data=self._data,
            options={CONF_DEVICES: self._devices},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: config_entries.ConfigEntry,
    ) -> EasyIRRemoteManagerOptionsFlow:
        """Return the options flow."""
        return EasyIRRemoteManagerOptionsFlow()


class EasyIRRemoteManagerOptionsFlow(config_entries.OptionsFlow):
    """Manage the remote settings and device/command catalog."""

    def __init__(self) -> None:
        self._device_id: str | None = None
        self._command_id: str | None = None
        self._format_detection_failed = False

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
        remote = self.config_entry.data.get(CONF_CONNECTION_TYPE) == CONNECTION_RHA
        current_emitter = self.config_entry.options.get(
            CONF_EMITTER_ENTITY_ID, self.config_entry.data[CONF_EMITTER_ENTITY_ID]
        )
        remote_emitters = _get_remote_emitters(self.hass) if remote else {}
        if remote and current_emitter not in remote_emitters:
            remote_emitters[current_emitter] = self.config_entry.options.get(
                CONF_REMOTE_EMITTER_ENTITY_ID,
                self.config_entry.data[CONF_REMOTE_EMITTER_ENTITY_ID],
            )
        emitters = sorted(
            set(remote_emitters if remote else _get_emitters(self.hass))
            | {current_emitter}
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            if user_input[CONF_EMITTER_ENTITY_ID] not in emitters:
                errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
            if remote:
                remote_id = remote_emitters.get(user_input[CONF_EMITTER_ENTITY_ID])
                action = user_input[CONF_PROXY_ACTION].strip().lower()
                if (
                    remote_id is None
                    or not valid_entity_id(remote_id)
                    or not remote_id.startswith("infrared.")
                ):
                    errors[CONF_EMITTER_ENTITY_ID] = "invalid_emitter"
                if not _valid_proxy(self.hass, action):
                    errors[CONF_PROXY_ACTION] = "invalid_proxy"
            if not errors:
                options = dict(self.config_entry.options)
                options[CONF_NAME] = name
                options[CONF_EMITTER_ENTITY_ID] = user_input[CONF_EMITTER_ENTITY_ID]
                if remote:
                    options[CONF_REMOTE_EMITTER_ENTITY_ID] = remote_id
                    options[CONF_PROXY_ACTION] = action.removeprefix(f"{DOMAIN}.")
                return self._save(options)

        fields: dict[Any, Any] = {
            vol.Required(
                CONF_NAME,
                default=self.config_entry.options.get(
                    CONF_NAME, self.config_entry.data[CONF_NAME]
                ),
            ): selector.TextSelector(),
            vol.Required(
                CONF_EMITTER_ENTITY_ID, default=current_emitter
            ): (
                _remote_emitter_selector(self.hass, remote_emitters)
                if remote
                else _entity_selector(emitters)
            ),
        }
        if remote:
            fields[
                vol.Required(
                    CONF_PROXY_ACTION,
                    default=f"{DOMAIN}."
                    + self.config_entry.options.get(
                        CONF_PROXY_ACTION, self.config_entry.data[CONF_PROXY_ACTION]
                    ),
                )
            ] = _proxy_action_selector(
                self.hass,
                self.config_entry.options.get(
                    CONF_PROXY_ACTION, self.config_entry.data[CONF_PROXY_ACTION]
                ),
            )
        return self.async_show_form(
            step_id="edit_remote",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_add_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Add a device group."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "required"
            if not errors:
                devices = dict(_devices(self.config_entry))
                device_id = _new_key(name, devices, "device")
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
                {vol.Required(CONF_DEVICE_ID): _key_selector(devices)}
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
                {vol.Required(CONF_DEVICE_ID): _key_selector(devices)}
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
                device = devices[self._device_id]
                for command_id in device.get(CONF_COMMANDS, {}):
                    async_remove_command_button(
                        self.hass,
                        self.config_entry.entry_id,
                        self._device_id,
                        command_id,
                    )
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
                {vol.Required(CONF_DEVICE_ID): _key_selector(devices)}
            ),
        )

    async def async_step_add_command_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Collect and validate a command."""
        assert self._device_id is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_NAME].strip():
                errors[CONF_NAME] = "required"
            if not errors:
                self._format_detection_failed = False
                self._command_id = _new_key(
                    user_input[CONF_NAME].strip(),
                    _devices(self.config_entry)[self._device_id][CONF_COMMANDS],
                    "command",
                )
                self._pending_command = dict(user_input)
                return await self.async_step_command_payload()
        return self.async_show_form(
            step_id="add_command_details",
            data_schema=_command_identity_schema(),
            errors=errors,
        )

    async def async_step_edit_command(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group containing the command to edit."""
        devices = _devices(self.config_entry)
        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID]
            return await self.async_step_edit_command_select()
        devices_with_commands = {
            device_id: device
            for device_id, device in devices.items()
            if device.get(CONF_COMMANDS)
        }
        if not devices_with_commands:
            return self.async_abort(reason="no_commands")
        return self.async_show_form(
            step_id="edit_command",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): _key_selector(
                        devices_with_commands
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
                {vol.Required(CONF_COMMAND_ID): _key_selector(commands)}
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
                self._format_detection_failed = False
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
            command_format = user_input.get(CONF_FORMAT)
            try:
                if command_format is None:
                    command_format = detect_command_format(payload, modulation)
                else:
                    build_ir_command(command_format, payload, modulation)
            except (TypeError, ValueError, KeyError) as err:
                errors["base"] = (
                    "invalid_command"
                    if CONF_FORMAT in user_input
                    else "format_not_detected"
                )
                self._validation_error = str(err)
                self._format_detection_failed = True
            if not errors:
                command_id = self._command_id
                assert command_id is not None
                devices = dict(_devices(self.config_entry))
                device = dict(devices[self._device_id])
                commands = dict(device[CONF_COMMANDS])
                commands[command_id] = {
                    CONF_NAME: pending[CONF_NAME].strip(),
                    CONF_FORMAT: command_format,
                    CONF_PAYLOAD: payload,
                    CONF_MODULATION_HZ: (
                        None if command_format == FORMAT_PRONTO else modulation
                    ),
                }
                device[CONF_COMMANDS] = commands
                devices[self._device_id] = device
                options = dict(self.config_entry.options)
                options[CONF_DEVICES] = devices
                self._validation_error = ""
                self._format_detection_failed = False
                return self._save(options)

        default_payload = ""
        default_modulation = DEFAULT_MODULATION_HZ
        if existing and self._device_id in _devices(self.config_entry):
            current = _devices(self.config_entry)[self._device_id][CONF_COMMANDS].get(
                self._command_id, {}
            )
            default_payload = current.get(CONF_PAYLOAD, "")
            default_modulation = current.get(
                CONF_MODULATION_HZ, DEFAULT_MODULATION_HZ
            ) or DEFAULT_MODULATION_HZ
        return self.async_show_form(
            step_id="command_payload",
            data_schema=_payload_schema(
                payload=(
                    user_input.get(CONF_PAYLOAD, default_payload)
                    if user_input
                    else default_payload
                ),
                modulation=(
                    user_input.get(CONF_MODULATION_HZ, default_modulation)
                    if user_input
                    else default_modulation
                ),
                include_format=self._format_detection_failed,
            ),
            errors=errors,
            description_placeholders={
                "validation_error": getattr(self, "_validation_error", "")
            },
        )

    async def async_step_delete_command(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Select a device group for command deletion."""
        devices_with_commands = {
            device_id: device
            for device_id, device in _devices(self.config_entry).items()
            if device.get(CONF_COMMANDS)
        }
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
                        devices_with_commands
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
                {vol.Required(CONF_COMMAND_ID): _key_selector(commands)}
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
                async_remove_command_button(
                    self.hass,
                    self.config_entry.entry_id,
                    self._device_id,
                    self._command_id,
                )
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
