"""Test configuration for Home Assistant compatibility."""

import habluetooth.util as habluetooth_util


if not hasattr(habluetooth_util, "recover_adapter"):
    def _recover_adapter(*_args, **_kwargs):
        raise RuntimeError("Unexpected call to the removed recover_adapter API")

    habluetooth_util.recover_adapter = _recover_adapter
