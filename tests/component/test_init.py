"""Component tests for integration setup and unload."""

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager import (
    _async_update_listener,
    async_migrate_entry,
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.easy_ir_remote_manager.const import CONF_NAME, DOMAIN, PLATFORMS
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest


async def test_migrate_hides_existing_remote_entity(hass) -> None:
    """Hide an existing remote entity without disabling it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={CONF_NAME: "Living room"},
        version=1,
        minor_version=0,
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    entity = registry.async_get_or_create(
        Platform.REMOTE, DOMAIN, entry.entry_id, config_entry=entry
    )

    assert await async_migrate_entry(hass, entry)

    updated_entity = registry.async_get(entity.entity_id)
    assert updated_entity is not None
    assert updated_entity.hidden_by == er.RegistryEntryHider.INTEGRATION
    assert updated_entity.disabled_by is None
    assert entry.minor_version == 1


async def test_setup_update_and_unload_entry(hass) -> None:
    """Forward platform setup, reload on updates, and unload cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={CONF_NAME: "Living room"},
        options={CONF_NAME: "Den"},
    )
    entry.add_to_hass(hass)
    with patch.object(
        hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock
    ) as setup:
        assert await async_setup_entry(hass, entry)
    assert entry.title == "Control IR · Den"
    setup.assert_awaited_once_with(entry, PLATFORMS)

    with patch.object(
        hass.config_entries, "async_reload", new_callable=AsyncMock
    ) as reload:
        await _async_update_listener(hass, entry)
    reload.assert_awaited_once_with(entry.entry_id)

    with patch.object(
        hass.config_entries, "async_unload_platforms", new_callable=AsyncMock
    ) as unload:
        unload.return_value = True
        assert await async_unload_entry(hass, entry)
    unload.assert_awaited_once_with(entry, PLATFORMS)


async def test_bridge_action_sends_and_rejects_bad_commands(hass) -> None:
    """Send only validated commands through the native emitter."""
    await async_setup(hass, {})
    data = {
        "remote_emitter_entity_id": "infrared.original",
        "command": {
            "format": "raw_timings",
            "payload": "9000 -4500",
            "modulation_hz": 38000,
        },
    }
    with patch(
        "custom_components.easy_ir_remote_manager.infrared.async_send_command",
        new_callable=AsyncMock,
    ) as send:
        await hass.services.async_call(DOMAIN, "send_infrared", data, blocking=True)
        assert send.await_args.args[1] == "infrared.original"
        assert send.await_args.args[2].get_raw_timings() == [9000, -4500]
        data["command"]["payload"] = "9000 4500"
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "send_infrared", data, blocking=True)
        assert send.await_count == 1
