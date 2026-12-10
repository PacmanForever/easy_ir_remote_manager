"""Tests for IR command parsing."""

import base64

import pytest

from custom_components.easy_ir_remote_manager.commands import (
    RawTimingCommand,
    build_ir_command,
    decode_tuya_zosung,
)
from custom_components.easy_ir_remote_manager.const import (
    FORMAT_PRONTO,
    FORMAT_RAW,
    FORMAT_TUYA_ZOSUNG,
)


def test_decode_tuya_zosung_literal_blocks() -> None:
    """Decode little-endian timings and restore alternating signs."""
    compressed = bytes(
        [
            0x07,
            0x28,
            0x23,
            0x94,
            0x11,
            0x30,
            0x02,
            0x30,
            0x02,
        ]
    )

    assert decode_tuya_zosung(base64.b64encode(compressed).decode()) == [
        9000,
        -4500,
        560,
        -560,
    ]


def test_decode_tuya_zosung_rejects_truncated_literal() -> None:
    """Reject incomplete compressed data instead of silently sending it."""
    with pytest.raises(ValueError, match="literal block is truncated"):
        decode_tuya_zosung(base64.b64encode(bytes([0x07, 0x01])).decode())


def test_build_raw_command_requires_alternating_signs() -> None:
    """Raw timings must start with a pulse and alternate pulse/space."""
    command = build_ir_command(FORMAT_RAW, "9000 -4500 560 -560", 38_000)

    assert isinstance(command, RawTimingCommand)
    assert command.modulation == 38_000
    assert command.get_raw_timings() == [9000, -4500, 560, -560]

    with pytest.raises(ValueError, match="alternate positive pulse"):
        build_ir_command(FORMAT_RAW, "9000 4500", 38_000)


def test_build_pronto_command_converts_learned_code_to_raw_timings() -> None:
    """Convert Pronto's carrier cycles and durations to native IR timings."""
    command = build_ir_command(FORMAT_PRONTO, "0000 006D 0001 0000 0010 0020")

    assert isinstance(command, RawTimingCommand)
    assert command.modulation == 38_029
    assert command.get_raw_timings() == [421, -841]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("0100 006D 0001 0000 0010 0020", "Only learned 0000"),
        ("0000 0000 0001 0000 0010 0020", "frequency divisor"),
        ("0000 006D 0002 0000 0010 0020", "timing count"),
    ],
)
def test_build_pronto_command_rejects_unsupported_or_malformed_codes(
    payload: str, message: str
) -> None:
    """Reject Pronto formats that cannot be converted into a valid signal."""
    with pytest.raises(ValueError, match=message):
        build_ir_command(FORMAT_PRONTO, payload)


def test_build_tuya_zosung_command_uses_known_carrier_default() -> None:
    """Zosung learned codes default to the documented 38 kHz carrier."""
    compressed = base64.b64encode(
        bytes([0x07, 0x28, 0x23, 0x94, 0x11, 0x30, 0x02, 0x30, 0x02])
    ).decode()

    command = build_ir_command(FORMAT_TUYA_ZOSUNG, compressed)

    assert isinstance(command, RawTimingCommand)
    assert command.modulation == 38_000
    assert command.get_raw_timings() == [9000, -4500, 560, -560]


def test_translations_have_no_literal_jinja_delimiters() -> None:
    """Guard against malformed HA translation arguments."""
    from pathlib import Path

    translations = (
        Path(__file__).parents[2]
        / "custom_components"
        / "easy_ir_remote_manager"
        / "strings.json"
    )
    for path in [translations, *translations.parent.parent.parent.glob("translations/*.json")]:
        text = path.read_text(encoding="utf-8")
        assert "{{" not in text
        assert "}}" not in text
