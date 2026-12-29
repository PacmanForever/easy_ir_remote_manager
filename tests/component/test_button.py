"""Component tests for per-command buttons."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager.button import (
    EasyIRCommandButton,
    async_setup_entry,
)
from custom_components.easy_ir_remote_manager.const import (
    CONF_COMMANDS,
    CONF_CONNECTION_TYPE,
    CONF_DEVICES,
    CONF_EMITTER_ENTITY_ID,
    CONF_FORMAT,
    CONF_MODULATION_HZ,
    CONF_NAME,
    CONF_PAYLOAD,
    CONF_PROXY_ACTION,
    CONF_REMOTE_EMITTER_ENTITY_ID,
    CONNECTION_RHA,
    DOMAIN,
    FORMAT_RAW,
    MANUFACTURER,
    MODEL,
)


@pytest.fixture
def entry() -> MockConfigEntry:
    """Return a remote with a television power command."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={
            CONF_NAME: "Living room",
            CONF_EMITTER_ENTITY_ID: "infrared.living_room",
        },
        options={
            CONF_DEVICES: {
                "television": {
                    CONF_NAME: "Television",
                    CONF_COMMANDS: {
                        "power": {
                            CONF_NAME: "Power",
                            CONF_FORMAT: FORMAT_RAW,
                            CONF_PAYLOAD: "9000 -4500 560 -560",
                            CONF_MODULATION_HZ: 38_000,
                        }
                    },
                }
            }
        },
    )


async def test_setup_creates_named_button_with_shared_device_info(hass, entry) -> None:
    """Create one button per catalog command under the virtual remote device."""
    added: list[EasyIRCommandButton] = []
    await async_setup_entry(hass, entry, added.extend)

    assert len(added) == 1
    button = added[0]
    assert button.name == "Television - Power"
    assert button.unique_id == f"{entry.entry_id}_television_power"
    device_info = button.device_info
    if isinstance(device_info, dict):
        identifiers = device_info["identifiers"]
        name = device_info["name"]
        manufacturer = device_info["manufacturer"]
        model = device_info["model"]
    else:
        identifiers = device_info.identifiers
        name = device_info.name
        manufacturer = device_info.manufacturer
        model = device_info.model
    assert identifiers == {(DOMAIN, entry.entry_id)}
    assert name == "Living room"
    assert manufacturer == MANUFACTURER
    assert model == MODEL


async def test_setup_removes_registry_buttons_missing_from_catalog(hass, entry) -> None:
    """Clean up button entities orphaned by a previous command deletion."""
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    stale_unique_id = f"{entry.entry_id}_television_removed"
    stale_entity = registry.async_get_or_create(
        "button",
        DOMAIN,
        stale_unique_id,
        config_entry=entry,
    )
    added: list[EasyIRCommandButton] = []

    await async_setup_entry(hass, entry, added.extend)

    assert registry.async_get(stale_entity.entity_id) is None
    assert len(added) == 1


async def test_button_press_sends_local_command(hass, entry) -> None:
    """Validate and send the command through the configured local emitter."""
    added: list[EasyIRCommandButton] = []
    await async_setup_entry(hass, entry, added.extend)
    button = added[0]
    button.hass = hass
    with patch.object(button, "_send_command", new_callable=AsyncMock) as send:
        await button.async_press()

    send.assert_awaited_once()
    assert send.await_args.args[0].get_raw_timings() == [9000, -4500, 560, -560]


async def test_button_press_uses_rha_proxy(hass, entry) -> None:
    """Send the saved command through the configured proxy action."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            CONF_CONNECTION_TYPE: CONNECTION_RHA,
            CONF_PROXY_ACTION: "source_send_infrared",
            CONF_REMOTE_EMITTER_ENTITY_ID: "infrared.source",
        },
    )
    added: list[EasyIRCommandButton] = []
    await async_setup_entry(hass, entry, added.extend)
    button = added[0]
    button.hass = hass
    proxy = AsyncMock()
    hass.services.async_register(DOMAIN, "source_send_infrared", proxy)

    await button.async_press()

    call = proxy.await_args.args[0]
    assert call.data[CONF_REMOTE_EMITTER_ENTITY_ID] == "infrared.source"
    assert call.data["command"][CONF_PAYLOAD] == "9000 -4500 560 -560"


async def test_button_reports_unavailable_emitter_and_bad_command(hass, entry) -> None:
    """Raise explicit errors rather than silently ignoring button presses."""
    added: list[EasyIRCommandButton] = []
    await async_setup_entry(hass, entry, added.extend)
    button = added[0]
    button.hass = hass
    button._attr_available = False
    with pytest.raises(HomeAssistantError):
        await button.async_press()

    button._attr_available = True
    button._command[CONF_PAYLOAD] = "9000 4500"
    with pytest.raises(HomeAssistantError):
        await button.async_press()


async def test_remote_remains_available_and_buttons_share_a_device(
    hass, entry, enable_custom_integrations
) -> None:
    """Keep the remote entity separate while grouping the command buttons."""
    entry.add_to_hass(hass)
    hass.states.async_set("infrared.living_room", "unknown")
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()

    entity_registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert {entity.domain for entity in entities} == {"remote", "button"}
    remote = next(entity for entity in entities if entity.domain == "remote")
    button = next(entity for entity in entities if entity.domain == "button")
    assert remote.device_id is None
    assert button.device_id is not None

    device_registry = dr.async_get(hass)
    device = device_registry.async_get(button.device_id)
    assert device is not None
    assert device.name == "Living room"


async def test_deleting_last_command_keeps_remote_and_removes_button(
    hass, entry, enable_custom_integrations
) -> None:
    """Reload after command deletion without leaving an empty remote device."""
    entry.add_to_hass(hass)
    hass.states.async_set("infrared.living_room", "unknown")
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()

    entity_registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    remote = next(entity for entity in entities if entity.domain == "remote")
    button = next(entity for entity in entities if entity.domain == "button")
    await hass.services.async_call(
        "remote",
        "delete_command",
        {"entity_id": remote.entity_id, "device": "television", "command": ["power"]},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.options[CONF_DEVICES]["television"][CONF_COMMANDS] == {}
    assert hass.states.get(remote.entity_id) is not None
    assert hass.states.get(button.entity_id) is None


async def test_options_flow_removes_deleted_button_from_entity_registry(
    hass, entry, enable_custom_integrations
) -> None:
    """Deleting a command in options must also remove its stale button entity."""
    entry.add_to_hass(hass)
    hass.states.async_set("infrared.living_room", "unknown")
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()

    entity_registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    remote = next(entity for entity in entities if entity.domain == "remote")
    button = next(entity for entity in entities if entity.domain == "button")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "delete_command"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {"device_id": "television"}
    )
    await hass.config_entries.options.async_configure(
        flow_id, {"command_id": "power"}
    )
    await hass.config_entries.options.async_configure(flow_id, {"confirm": True})
    await hass.async_block_till_done()

    assert entry.options[CONF_DEVICES]["television"][CONF_COMMANDS] == {}
    assert entity_registry.async_get(button.entity_id) is None
    assert hass.states.get(remote.entity_id) is not None
    assert hass.states.get(button.entity_id) is None
