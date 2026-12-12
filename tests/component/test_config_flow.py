"""Component tests for configuration and catalog management flows."""

import base64
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager.const import (
    CONF_COMMANDS,
    CONF_COMMAND_ID,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_ENTITY_KEY,
    CONF_FORMAT,
    CONF_MODULATION_HZ,
    CONF_NAME,
    CONF_PAYLOAD,
    CONF_PROXY_ACTION,
    CONF_REMOTE_EMITTER_ENTITY_ID,
    CONNECTION_RHA,
    DOMAIN,
    FORMAT_NEC,
    FORMAT_PRONTO,
    FORMAT_RAW,
    FORMAT_TUYA_ZOSUNG,
)
from custom_components.easy_ir_remote_manager.commands import (
    build_ir_command,
    detect_command_format,
)
from custom_components.easy_ir_remote_manager.config_flow import (
    _get_remote_emitters,
    _payload_schema,
    _proxy_action_selector,
    _remote_emitter_selector,
    _valid_proxy,
)

EMITTER = "infrared.living_room"
REMOTE_DATA = {
    CONF_NAME: "Living room",
    CONF_ENTITY_KEY: "living_room",
    CONF_EMITTER_ENTITY_ID: EMITTER,
}


@pytest.fixture(autouse=True)
def enable_custom_integrations_fixture(enable_custom_integrations):
    """Allow Home Assistant to load this custom integration's config flow."""


async def test_user_flow_creates_catalog_without_manual_ids(hass) -> None:
    """Create a remote and command using only names."""
    with patch(
        "custom_components.easy_ir_remote_manager.config_flow.infrared.async_get_emitters",
        return_value=[],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "local"}
        )
        assert result["reason"] == "no_emitters"

    with patch(
        "custom_components.easy_ir_remote_manager.config_flow.infrared.async_get_emitters",
        return_value=[EMITTER],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        flow_id = result["flow_id"]
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "local"}
        )
        result = await hass.config_entries.flow.async_configure(
            flow_id,
            {
                CONF_NAME: " ",
                CONF_EMITTER_ENTITY_ID: EMITTER,
            },
        )
        assert result["errors"] == {CONF_NAME: "required"}
        result = await hass.config_entries.flow.async_configure(
            flow_id,
            {
                CONF_NAME: "Living room",
                CONF_EMITTER_ENTITY_ID: EMITTER,
            },
        )
        assert result["step_id"] == "catalog"
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "initial_device"}
        )
        await hass.config_entries.flow.async_configure(flow_id, {CONF_NAME: "Television"})
        await hass.config_entries.flow.async_configure(flow_id, {"next_step_id": "initial_command"})
        await hass.config_entries.flow.async_configure(flow_id, {CONF_DEVICE_ID: "television"})
        await hass.config_entries.flow.async_configure(
            flow_id, {CONF_NAME: "Power"}
        )
        result = await hass.config_entries.flow.async_configure(
            flow_id, {CONF_PAYLOAD: "9000 4500", CONF_MODULATION_HZ: 38_000}
        )
        assert result["errors"]["base"] == "format_not_detected"
        await hass.config_entries.flow.async_configure(
            flow_id,
            {
                CONF_FORMAT: FORMAT_RAW,
                CONF_PAYLOAD: "9000 -4500",
                CONF_MODULATION_HZ: 38_000,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "finish"}
        )
    assert result["type"] == "create_entry"
    assert result["title"] == "Control IR · Living room"
    assert CONF_ENTITY_KEY not in result["data"]
    assert result["options"][CONF_DEVICES]["television"][CONF_COMMANDS]["power"][
        CONF_PAYLOAD
    ] == "9000 -4500"


async def test_remote_flow_validates_emitter_and_proxy(hass) -> None:
    """Derive the original emitter ID from the RHA connection prefix."""
    rha_entry = MockConfigEntry(
        domain="remote_homeassistant",
        title="Emitter Home Assistant",
        unique_id="remote_one_instance",
        options={"entity_prefix": "ha1_"},
    )
    rha_entry.add_to_hass(hass)
    other_rha_entry = MockConfigEntry(
        domain="remote_homeassistant",
        title="Second emitter Home Assistant",
        unique_id="remote_two_instance",
        options={"entity_prefix": "ha2_"},
    )
    other_rha_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "infrared",
        "remote_homeassistant",
        f"{rha_entry.unique_id[:16]}_infrared.ha1_mirrored",
        suggested_object_id="ha1_mirrored",
    )
    registry.async_get_or_create(
        "infrared",
        "remote_homeassistant",
        f"{other_rha_entry.unique_id[:16]}_infrared.ha2_mirrored",
        suggested_object_id="ha2_mirrored",
    )
    hass.states.async_set(
        "infrared.ha1_mirrored",
        "unknown",
        {"device_class": "emitter", "friendly_name": "Living room emitter"},
    )
    hass.states.async_set(
        "infrared.ha2_mirrored",
        "unknown",
        {"device_class": "emitter", "friendly_name": "Living room emitter"},
    )
    hass.services.async_register(DOMAIN, "other_send_infrared", lambda call: None)
    remote_emitters = _get_remote_emitters(hass)
    assert remote_emitters == {
        "infrared.ha1_mirrored": "infrared.mirrored",
        "infrared.ha2_mirrored": "infrared.mirrored",
    }
    emitter_selector = _remote_emitter_selector(hass, remote_emitters)
    assert emitter_selector.config["options"] == [
        {
            "value": "infrared.ha1_mirrored",
            "label": "Living room emitter (infrared.mirrored) - Emitter Home Assistant, ha1_",
        },
        {
            "value": "infrared.ha2_mirrored",
            "label": "Living room emitter (infrared.mirrored) - Second emitter Home Assistant, ha2_",
        }
    ]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    flow_id = result["flow_id"]
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"next_step_id": "rha"}
    )
    assert result["step_id"] == "rha"
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["step_id"] == "rha_details"
    values = {
        CONF_NAME: "Remote",
        CONF_EMITTER_ENTITY_ID: "infrared.ha1_mirrored",
        CONF_PROXY_ACTION: f"{DOMAIN}.other_send_infrared",
    }
    result = await hass.config_entries.flow.async_configure(flow_id, values)
    assert result["step_id"] == "catalog"
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"next_step_id": "finish"}
    )
    assert result["data"][CONF_CONNECTION_TYPE] == CONNECTION_RHA
    assert result["data"][CONF_PROXY_ACTION] == "other_send_infrared"
    assert result["data"][CONF_REMOTE_EMITTER_ENTITY_ID] == "infrared.mirrored"
    assert result["data"][CONF_EMITTER_ENTITY_ID] == "infrared.ha1_mirrored"
    assert result["options"][CONF_DEVICES] == {}


def test_proxy_action_selector_lists_available_prefixed_actions(hass) -> None:
    """Offer configured proxy actions, not the unprefixed local action."""
    hass.services.async_register(DOMAIN, "send_infrared", lambda call: None)
    hass.services.async_register(DOMAIN, "remote_send_infrared", lambda call: None)

    action_selector = _proxy_action_selector(hass)

    assert action_selector.config["options"] == [
        f"{DOMAIN}.remote_send_infrared"
    ]
    assert not _valid_proxy(hass, f"{DOMAIN}.send_infrared")


@pytest.mark.parametrize(
    ("format_value", "payload"),
    [
        (FORMAT_PRONTO, "0000 006D 0001 0000 0010 0020"),
        (FORMAT_NEC, "0x00:0xFF"),
        (FORMAT_RAW, "9000 -4500"),
        (
            FORMAT_TUYA_ZOSUNG,
            base64.b64encode(
                bytes([0x07, 0x28, 0x23, 0x94, 0x11, 0x30, 0x02, 0x30, 0x02])
            ).decode(),
        ),
    ],
)
def test_payload_schema_accepts_each_signal_format(
    format_value: str, payload: str
) -> None:
    """Validate the automatic signal form and parse every supported format."""
    data = _payload_schema()({CONF_PAYLOAD: payload})
    assert data[CONF_PAYLOAD] == payload
    assert data[CONF_MODULATION_HZ] == 38_000.0
    modulation = data[CONF_MODULATION_HZ]
    assert detect_command_format(payload, modulation) == format_value
    build_ir_command(format_value, payload, modulation)


async def test_remote_options_update_proxy_and_original_emitter(hass) -> None:
    """Keep remote connection settings editable after creation."""
    rha_entry = MockConfigEntry(
        domain="remote_homeassistant",
        unique_id="remote_options_instance",
        options={"entity_prefix": "ha1_"},
    )
    rha_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for object_id in ("ha1_mirrored", "ha1_new"):
        entity_id = f"infrared.{object_id}"
        registry.async_get_or_create(
            "infrared",
            "remote_homeassistant",
            f"{rha_entry.unique_id[:16]}_infrared.{object_id}",
            suggested_object_id=object_id,
        )
        hass.states.async_set(entity_id, "unknown", {"device_class": "emitter"})

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_NAME: "Remote",
            CONF_EMITTER_ENTITY_ID: "infrared.ha1_mirrored",
            CONF_CONNECTION_TYPE: CONNECTION_RHA,
            CONF_REMOTE_EMITTER_ENTITY_ID: "infrared.original",
            CONF_PROXY_ACTION: "source_send_infrared",
        },
    )
    entry.add_to_hass(hass)
    hass.services.async_register(DOMAIN, "new_send_infrared", lambda call: None)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "edit_remote"}
    )
    values = {
        CONF_NAME: "Remote",
        CONF_EMITTER_ENTITY_ID: "infrared.ha1_new",
        CONF_PROXY_ACTION: f"{DOMAIN}.new_send_infrared",
    }
    await hass.config_entries.options.async_configure(flow_id, values)
    assert entry.options[CONF_EMITTER_ENTITY_ID] == "infrared.ha1_new"
    assert entry.options[CONF_REMOTE_EMITTER_ENTITY_ID] == "infrared.new"
    assert entry.options[CONF_PROXY_ACTION] == "new_send_infrared"


async def test_options_flow_adds_and_edits_device_and_command(hass) -> None:
    """Exercise command validation and successful catalog updates."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=REMOTE_DATA,
        options={CONF_DEVICES: {}},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_device"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: " "}
    )
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: "Television"}
    )
    assert result["type"] == "create_entry"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_device"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: "Television"}
    )
    assert "television_2" in entry.options[CONF_DEVICES]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_command"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_NAME: " "},
    )
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_NAME: "Power"},
    )
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_PAYLOAD: "9000 4500", CONF_MODULATION_HZ: 38_000},
    )
    assert result["errors"]["base"] == "format_not_detected"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {
            CONF_FORMAT: FORMAT_RAW,
            CONF_PAYLOAD: "9000 -4500 560 -560",
            CONF_MODULATION_HZ: 38_000,
        },
    )
    assert result["type"] == "create_entry"
    command = entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"]
    assert command[CONF_PAYLOAD] == "9000 -4500 560 -560"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "edit_device"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    result = await hass.config_entries.options.async_configure(flow_id, {CONF_NAME: " "})
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: "TV"}
    )
    assert entry.options[CONF_DEVICES]["television"][CONF_NAME] == "TV"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "edit_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_COMMAND_ID: "power"}
    )
    assert result["step_id"] == "command_payload"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {
            CONF_NAME: " ",
            CONF_PAYLOAD: "560 -560",
            CONF_MODULATION_HZ: 38_000,
        },
    )
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {
            CONF_NAME: "Power toggle",
            CONF_PAYLOAD: "560 -560",
            CONF_MODULATION_HZ: 38_000,
        },
    )
    assert result["type"] == "create_entry"
    updated = entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"]
    assert updated[CONF_NAME] == "Power toggle"
    assert updated[CONF_PAYLOAD] == "560 -560"


async def test_options_flow_edits_remote_and_deletes_catalog_items(hass) -> None:
    """Cover emitter updates and confirmed/cancelled device and command removal."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=REMOTE_DATA,
        options={
            CONF_DEVICES: {
                "television": {
                    CONF_NAME: "Television",
                    CONF_COMMANDS: {
                        "power": {
                            CONF_NAME: "Power",
                            CONF_FORMAT: FORMAT_RAW,
                            CONF_PAYLOAD: "9000 -4500",
                            CONF_MODULATION_HZ: 38_000,
                        }
                    },
                }
            }
        },
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.easy_ir_remote_manager.config_flow.infrared.async_get_emitters",
        return_value=[],
    ):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        flow_id = result["flow_id"]
        await hass.config_entries.options.async_configure(
            flow_id, {"next_step_id": "edit_remote"}
        )
        result = await hass.config_entries.options.async_configure(
            flow_id,
            {CONF_NAME: " ", CONF_EMITTER_ENTITY_ID: EMITTER},
        )
        assert result["errors"] == {CONF_NAME: "required"}
        result = await hass.config_entries.options.async_configure(
            flow_id, {CONF_NAME: "Den", CONF_EMITTER_ENTITY_ID: EMITTER}
        )
    assert result["type"] == "create_entry"
    assert entry.options[CONF_NAME] == "Den"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "delete_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_COMMAND_ID: "power"}
    )
    await hass.config_entries.options.async_configure(flow_id, {"confirm": False})
    assert "power" in entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "delete_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_COMMAND_ID: "power"}
    )
    await hass.config_entries.options.async_configure(flow_id, {"confirm": True})
    assert not entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_NAME: "Power"},
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_PAYLOAD: "9000 -4500", CONF_MODULATION_HZ: 38_000}
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "delete_device"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    await hass.config_entries.options.async_configure(flow_id, {"confirm": False})
    assert "television" in entry.options[CONF_DEVICES]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "delete_device"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    await hass.config_entries.options.async_configure(flow_id, {"confirm": True})
    assert "television" not in entry.options[CONF_DEVICES]


async def test_options_flow_aborts_when_catalog_selection_is_empty(hass) -> None:
    """Show explicit empty-state aborts for options that require catalog items."""
    entry = MockConfigEntry(
        domain=DOMAIN, title="Living room", data=REMOTE_DATA, options={}
    )
    entry.add_to_hass(hass)
    for step in ("edit_device", "delete_device", "add_command"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": step}
        )
        assert result["type"] == "abort"
        assert result["reason"] == "no_devices"
    for step in ("edit_command", "delete_command"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": step}
        )
        assert result["type"] == "abort"
        assert result["reason"] == "no_commands"


async def test_options_flow_generates_unique_command_keys(
    hass,
) -> None:
    """Keep distinct commands with the same name."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=REMOTE_DATA,
        options={
            CONF_DEVICES: {
                "television": {
                    CONF_NAME: "Television",
                    CONF_COMMANDS: {
                        "power": {
                            CONF_NAME: "Power",
                            CONF_FORMAT: FORMAT_RAW,
                            CONF_PAYLOAD: "9000 -4500",
                            CONF_MODULATION_HZ: 38_000,
                        }
                    },
                }
            }
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_NAME: "Power"},
    )
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_PAYLOAD: "9000 -4500", CONF_MODULATION_HZ: 38_000}
    )
    assert "power_2" in entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]
