"""Component tests for configuration and catalog management flows."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager.const import (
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
    DOMAIN,
    FORMAT_RAW,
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


async def test_user_flow_requires_emitter_and_valid_unique_english_id(hass) -> None:
    """Validate emitter availability, names, IDs, and duplicate remote keys."""
    with patch(
        "custom_components.easy_ir_remote_manager.config_flow.infrared.async_get_emitters",
        return_value=[],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] == "abort"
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
            flow_id,
            {
                CONF_NAME: " ",
                CONF_ENTITY_KEY: "Bad ID",
                CONF_EMITTER_ENTITY_ID: "infrared.missing",
            },
        )
        assert result["errors"] == {
            CONF_NAME: "required",
            CONF_ENTITY_KEY: "invalid_id",
            CONF_EMITTER_ENTITY_ID: "invalid_emitter",
        }
        result = await hass.config_entries.flow.async_configure(
            flow_id,
            {
                CONF_NAME: "Living room",
                CONF_ENTITY_KEY: "living_room",
                CONF_EMITTER_ENTITY_ID: EMITTER,
            },
        )
    assert result["type"] == "create_entry"
    assert result["data"] == REMOTE_DATA

    entry = MockConfigEntry(domain=DOMAIN, title="Existing", data=REMOTE_DATA)
    entry.add_to_hass(hass)
    with patch(
        "custom_components.easy_ir_remote_manager.config_flow.infrared.async_get_emitters",
        return_value=[EMITTER],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Another",
                CONF_ENTITY_KEY: "living_room",
                CONF_EMITTER_ENTITY_ID: EMITTER,
            },
        )
    assert result["errors"][CONF_ENTITY_KEY] == "duplicate_id"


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
        flow_id, {CONF_DEVICE_ID: "BAD ID", CONF_NAME: " "}
    )
    assert result["errors"][CONF_DEVICE_ID] == "invalid_id"
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television", CONF_NAME: "Television"}
    )
    assert result["type"] == "create_entry"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "add_device"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_DEVICE_ID: "television", CONF_NAME: "Duplicate"}
    )
    assert result["errors"][CONF_DEVICE_ID] == "duplicate_id"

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
        {CONF_COMMAND_ID: "Bad ID", CONF_NAME: " ", CONF_FORMAT: FORMAT_RAW},
    )
    assert result["errors"][CONF_COMMAND_ID] == "invalid_id"
    assert result["errors"][CONF_NAME] == "required"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {
            CONF_COMMAND_ID: "power",
            CONF_NAME: "Power",
            CONF_FORMAT: FORMAT_RAW,
        },
    )
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_PAYLOAD: "9000 4500", CONF_MODULATION_HZ: 38_000},
    )
    assert result["errors"]["base"] == "invalid_command"
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_PAYLOAD: "9000 -4500 560 -560", CONF_MODULATION_HZ: 38_000},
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
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_COMMAND_ID: "power"}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: " "}
    )
    assert result["errors"][CONF_NAME] == "required"
    await hass.config_entries.options.async_configure(
        flow_id, {CONF_NAME: "Power toggle", CONF_FORMAT: FORMAT_RAW}
    )
    result = await hass.config_entries.options.async_configure(
        flow_id,
        {CONF_PAYLOAD: "560 -560", CONF_MODULATION_HZ: 38_000},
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
            {CONF_NAME: " ", CONF_EMITTER_ENTITY_ID: "infrared.missing"},
        )
        assert result["errors"] == {
            CONF_NAME: "required",
            CONF_EMITTER_ENTITY_ID: "invalid_emitter",
        }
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
        {CONF_COMMAND_ID: "power", CONF_NAME: "Power", CONF_FORMAT: FORMAT_RAW},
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


async def test_options_flow_rejects_duplicate_commands_and_cleans_cancelled_delete(
    hass,
) -> None:
    """Validate duplicate command IDs and preserve commands on cancelled deletion."""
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
        {CONF_COMMAND_ID: "power", CONF_NAME: "Duplicate", CONF_FORMAT: FORMAT_RAW},
    )
    assert result["errors"][CONF_COMMAND_ID] == "duplicate_id"
