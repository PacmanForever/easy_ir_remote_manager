"""Component tests for the remote entity."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager.const import (
    CONF_COMMANDS,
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
from custom_components.easy_ir_remote_manager.remote import EasyIRRemoteManagerRemote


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
