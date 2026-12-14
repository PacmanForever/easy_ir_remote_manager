"""Component tests for the remote entity."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service import _load_services_file
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager.const import (
    CONF_COMMANDS,
    CONF_CONNECTION_TYPE,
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
    FORMAT_RAW,
    MANUFACTURER,
    MODEL,
)
from custom_components.easy_ir_remote_manager.remote import EasyIRRemoteManagerRemote


def test_remote_has_sibling_style_device_info(entry) -> None:
    """Expose the owner and model on the shared virtual remote device."""
    device_info = EasyIRRemoteManagerRemote(entry).device_info

    if isinstance(device_info, dict):
        assert device_info["name"] == "Living room"
        assert device_info["manufacturer"] == MANUFACTURER
        assert device_info["model"] == MODEL
    else:
        assert device_info.name == "Living room"
        assert device_info.manufacturer == MANUFACTURER
        assert device_info.model == MODEL


@pytest.fixture
def entry() -> MockConfigEntry:
    """Return a remote with one stored command."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={
            CONF_NAME: "Living room",
            CONF_ENTITY_KEY: "living_room",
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


async def test_remote_resolves_and_sends_stored_command(hass, entry) -> None:
    """Send commands by the configured English device and command IDs."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    with patch.object(remote, "_send_command", new_callable=AsyncMock) as send:
        await remote.async_send_command(command=["power"], device="television")

    send.assert_awaited_once()
    command = send.await_args.args[0]
    assert command.get_raw_timings() == [9000, -4500, 560, -560]
    assert command.modulation == 38_000


async def test_remote_rejects_unknown_command(hass, entry) -> None:
    """Report unknown catalog keys instead of silently succeeding."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass

    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(command=["volume_up"], device="television")


async def test_remote_resolves_renamed_command_by_display_name(hass, entry) -> None:
    """Allow the current display name when sending a command by name."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    command_record = entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"]
    command_record[CONF_NAME] = "Refreda"

    with patch(
        "custom_components.easy_ir_remote_manager.remote.async_transmit_command",
        new_callable=AsyncMock,
    ) as transmit:
        await remote.async_send_command(command=["rEfReDa"], device="television")

    transmit.assert_awaited_once()
    assert transmit.await_args.args[-1] == command_record


async def test_remote_rejects_ambiguous_command_display_name(hass, entry) -> None:
    """Avoid choosing arbitrarily when multiple commands share a name."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    commands = entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]
    commands["power_2"] = {**commands["power"], CONF_NAME: "Power"}

    with pytest.raises(HomeAssistantError) as error:
        await remote.async_send_command(command=["Power"], device="television")

    assert error.value.translation_key == "command_name_ambiguous"


async def test_remote_uses_native_infrared_consumer_api(hass, entry) -> None:
    """Delegate the actual transmission to HA's Infrared helper."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    from homeassistant.components.infrared import helpers

    command = remote._entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"]
    from custom_components.easy_ir_remote_manager.commands import validate_command_record

    with patch.object(helpers, "async_send_command", new_callable=AsyncMock) as send:
        await remote._send_command(validate_command_record(command))

    send.assert_awaited_once()
    assert send.await_args.args[1] == "infrared.living_room"


async def test_remote_sends_command_through_proxy_and_propagates_errors(hass, entry) -> None:
    """Use the remote emitter ID and surface transmission errors."""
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
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    proxy = AsyncMock()
    hass.services.async_register(DOMAIN, "source_send_infrared", proxy)
    await remote.async_send_command(command=["power"], device="television")
    call = proxy.await_args.args[0]
    assert call.data[CONF_REMOTE_EMITTER_ENTITY_ID] == "infrared.source"
    assert call.data["command"][CONF_PAYLOAD] == "9000 -4500 560 -560"
    proxy.side_effect = HomeAssistantError("Disconnected")
    with pytest.raises(HomeAssistantError, match="Disconnected"):
        await remote.async_send_command(command=["power"], device="television")


async def test_proxy_forwards_to_native_infrared_action(hass, entry) -> None:
    """Run the full catalog-to-bridge path through HA actions."""
    from custom_components.easy_ir_remote_manager import async_setup

    await async_setup(hass, {})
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

    async def proxy(call):
        await hass.services.async_call(
            DOMAIN, "send_infrared", call.data.copy(), blocking=True
        )

    hass.services.async_register(DOMAIN, "source_send_infrared", proxy)
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    with patch(
        "custom_components.easy_ir_remote_manager.infrared.async_send_command",
        new_callable=AsyncMock,
    ) as send:
        await remote.async_send_command(command=["power"], device="television")
        assert send.await_args.args[1] == "infrared.source"
        assert send.await_args.args[2].get_raw_timings() == [9000, -4500, 560, -560]


async def test_catalog_attributes_show_stable_keys(hass, entry) -> None:
    """Expose the keys required to call remote actions."""
    remote = EasyIRRemoteManagerRemote(entry)
    assert remote.extra_state_attributes["catalog"] == {
        "television": {
            "name": "Television",
            "commands": {"power": "Power"},
        }
    }


async def test_home_assistant_generates_entity_id_for_new_remote(
    hass, enable_custom_integrations
) -> None:
    """New remotes get a name-based entity ID without a configuration key."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={CONF_NAME: "Living room", CONF_EMITTER_ENTITY_ID: "infrared.living_room"},
        options={CONF_DEVICES: {}},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("infrared.living_room", "unknown")
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    remote_state = hass.states.get("remote.living_room")
    assert remote_state is not None
    assert remote_state.state == "on"
    integration = await async_get_integration(hass, DOMAIN)
    descriptions = await hass.async_add_executor_job(_load_services_file, integration)
    assert "send_infrared" in descriptions


async def test_remote_rejects_unavailable_or_missing_device(hass, entry) -> None:
    """Report emitter and device failures rather than silently ignoring them."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    remote._attr_available = False
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(command=["power"], device="television")

    remote._attr_available = True
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(command=["power"])
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(command=["power"], device="missing")


async def test_remote_rejects_invalid_records_and_repeat_parameters(hass, entry) -> None:
    """Validate stored command data and repeat/delay arguments."""
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"][
        CONF_FORMAT
    ] = "unsupported"
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(command=["power"], device="television")

    entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]["power"][
        CONF_FORMAT
    ] = FORMAT_RAW
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(
            command=["power"], device="television", num_repeats="many"
        )
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(
            command=["power"], device="television", num_repeats=0
        )
    with pytest.raises(HomeAssistantError):
        await remote.async_send_command(
            command=["power"], device="television", delay_secs=-1
        )


async def test_remote_repeats_commands_and_deletes_selected_command(hass, entry) -> None:
    """Send repeated commands with delay and persist command deletion."""
    entry.add_to_hass(hass)
    remote = EasyIRRemoteManagerRemote(entry)
    remote.hass = hass
    with (
        patch.object(remote, "_send_command", new_callable=AsyncMock) as send,
        patch(
            "custom_components.easy_ir_remote_manager.remote.asyncio.sleep",
            new_callable=AsyncMock,
        ) as sleep,
    ):
        await remote.async_send_command(
            command=["power"], device="television", num_repeats=2, delay_secs=0.1
        )
    assert send.await_count == 2
    sleep.assert_awaited_once_with(0.1)

    with pytest.raises(HomeAssistantError):
        await remote.async_delete_command(command=["power"], device="missing")
    with pytest.raises(HomeAssistantError):
        await remote.async_delete_command(
            command=["power", "unknown"], device="television"
        )
    await remote.async_delete_command(command=["power"], device="television")
    assert not entry.options[CONF_DEVICES]["television"][CONF_COMMANDS]


async def test_remote_setup_adds_entity(hass, entry) -> None:
    """Create one Remote entity from the config entry."""
    from custom_components.easy_ir_remote_manager.remote import async_setup_entry

    added: list = []
    await async_setup_entry(hass, entry, added.extend)

    assert len(added) == 1
    assert isinstance(added[0], EasyIRRemoteManagerRemote)
