"""Component tests for integration setup and unload."""

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easy_ir_remote_manager import (
    _async_update_listener,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.easy_ir_remote_manager.const import DOMAIN, PLATFORMS


async def test_setup_update_and_unload_entry(hass) -> None:
    """Forward platform setup, reload on updates, and unload cleanly."""
    entry = MockConfigEntry(domain=DOMAIN, title="Living room", data={})
    entry.add_to_hass(hass)
    with patch.object(
        hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock
    ) as setup:
        assert await async_setup_entry(hass, entry)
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
