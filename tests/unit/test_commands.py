"""Tests for IR command parsing."""

import base64

import pytest

from custom_components.easy_ir_remote_manager.commands import (
    RawTimingCommand,
    build_ir_command,
    detect_command_format,
    decode_tuya_zosung,
    validate_command_record,
)
from custom_components.easy_ir_remote_manager.const import (
    FORMAT_NEC,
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


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("not base64", "valid Base64"),
        ("", "buffer is empty"),
        (base64.b64encode(b"\x00\x01").decode(), "16-bit values"),
        (base64.b64encode(b"\x01\x00\x00").decode(), "zero duration"),
        (base64.b64encode(b"\xe0").decode(), "match length is truncated"),
        (base64.b64encode(b"\x20\x00").decode(), "before the output buffer"),
    ],
)
def test_decode_tuya_zosung_rejects_invalid_buffers(
    payload: str, message: str
) -> None:
    """Reject invalid compression blocks and invalid timing values."""
    with pytest.raises(ValueError, match=message):
        decode_tuya_zosung(payload)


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


def test_build_pronto_command_rejects_invalid_hex() -> None:
    """Reject malformed Pronto words instead of accepting partial data."""
    with pytest.raises(ValueError, match="hexadecimal words"):
        build_ir_command(FORMAT_PRONTO, "0000 006D xyz")
    with pytest.raises(ValueError, match="complete four-word header"):
        build_ir_command(FORMAT_PRONTO, "0000")


@pytest.mark.parametrize(
    ("command_format", "payload", "modulation", "message"),
    [
        (FORMAT_RAW, " ", 38_000, "At least one raw timing"),
        (FORMAT_RAW, "9000 nope", 38_000, "signed integer"),
        (FORMAT_RAW, "9000 -560", 0, "greater than zero"),
        (FORMAT_RAW, "9000 -560", "bad", "must be an integer"),
        ("nec", "not-a-pair", None, "address:command"),
        ("nec", "bad:0x10", None, "must be integers"),
        ("unknown", "code", None, "Unsupported IR command format"),
    ],
)
def test_build_ir_command_rejects_invalid_input(
    command_format: str, payload: str, modulation: object, message: str
) -> None:
    """Reject malformed raw, NEC, and unsupported command formats."""
    with pytest.raises(ValueError, match=message):
        build_ir_command(command_format, payload, modulation)


def test_validate_command_record_requires_expected_fields() -> None:
    """Surface malformed persisted command records."""
    with pytest.raises(KeyError):
        validate_command_record({})


def test_build_tuya_zosung_command_uses_known_carrier_default() -> None:
    """Zosung learned codes default to the documented 38 kHz carrier."""
    compressed = base64.b64encode(
        bytes([0x07, 0x28, 0x23, 0x94, 0x11, 0x30, 0x02, 0x30, 0x02])
    ).decode()

    command = build_ir_command(FORMAT_TUYA_ZOSUNG, compressed)

    assert isinstance(command, RawTimingCommand)
    assert command.modulation == 38_000
    assert command.get_raw_timings() == [9000, -4500, 560, -560]


@pytest.mark.parametrize(
    ("payload", "expected_format"),
    [
        ("0000 006D 0001 0000 0010 0020", FORMAT_PRONTO),
        ("0x20:0x10", FORMAT_NEC),
        ("9000 -4500 560 -560", FORMAT_RAW),
        (
            base64.b64encode(
                bytes([0x07, 0x28, 0x23, 0x94, 0x11, 0x30, 0x02, 0x30, 0x02])
            ).decode(),
            FORMAT_TUYA_ZOSUNG,
        ),
    ],
)
def test_detect_command_format(payload: str, expected_format: str) -> None:
    """Recognize each supported signal representation from its content."""
    assert detect_command_format(payload) == expected_format


def test_detect_command_format_rejects_unrecognized_signal() -> None:
    """Require manual format selection when no parser accepts the signal."""
    with pytest.raises(ValueError, match="could not be detected"):
        detect_command_format("not a supported signal")


def test_translations_have_no_literal_jinja_delimiters() -> None:
    """Guard against malformed HA translation arguments."""
    import json
    from pathlib import Path

    translations = (
        Path(__file__).parents[2]
        / "custom_components"
        / "easy_ir_remote_manager"
        / "strings.json"
    )
    def check_strings(value):
        if isinstance(value, dict):
            for item in value.values():
                check_strings(item)
        elif isinstance(value, list):
            for item in value:
                check_strings(item)
        elif isinstance(value, str):
            assert "{{" not in value
            assert "}}" not in value

    for path in [translations, *translations.parent.joinpath("translations").glob("*.json")]:
        check_strings(json.loads(path.read_text(encoding="utf-8")))
