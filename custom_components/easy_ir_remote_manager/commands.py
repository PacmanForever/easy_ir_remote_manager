"""IR command parsing and Tuya/Zosung learned-code decoding."""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from homeassistant.components.infrared import InfraredCommand
from infrared_protocols.commands.nec import NECCommand

from .const import (
    COMMAND_FORMATS,
    DEFAULT_MODULATION_HZ,
    FORMAT_NEC,
    FORMAT_PRONTO,
    FORMAT_RAW,
    FORMAT_TUYA_ZOSUNG,
)


class RawTimingCommand(InfraredCommand):
    """Infrared command made from signed raw timings."""

    def __init__(self, timings: list[int], modulation_hz: int) -> None:
        super().__init__(modulation=modulation_hz)
        self._timings = timings

    def get_raw_timings(self) -> list[int]:
        """Return the signed pulse and space durations in microseconds."""
        return self._timings


def _strip_wrapping_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1].strip()
    return value


def decode_tuya_zosung(payload: str) -> list[int]:
    """Decode a Zosung Base64 compressed buffer to signed timings."""
    encoded = _strip_wrapping_quotes(payload)
    try:
        compressed = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as err:
        raise ValueError("The value is not valid Base64") from err
    if not compressed:
        raise ValueError("The Zosung buffer is empty")

    output = bytearray()
    position = 0
    while position < len(compressed):
        header = compressed[position]
        position += 1
        block_type = header >> 5
        if block_type == 0:
            length = (header & 0x1F) + 1
            end = position + length
            if end > len(compressed):
                raise ValueError("The Zosung literal block is truncated")
            output.extend(compressed[position:end])
            position = end
            continue

        length = block_type + 2
        if length == 9:
            while position < len(compressed) and compressed[position] == 0xFF:
                length += 0xFF
                position += 1
            if position >= len(compressed):
                raise ValueError("The Zosung match length is truncated")
            length += compressed[position]
            position += 1
        if position >= len(compressed):
            raise ValueError("The Zosung match distance is truncated")

        distance = ((header & 0x1F) << 8) | compressed[position]
        position += 1
        offset = distance + 1
        if offset > len(output):
            raise ValueError("The Zosung match points before the output buffer")
        for _ in range(length):
            output.append(output[-offset])

    if not output or len(output) % 2:
        raise ValueError("The decoded Zosung timing buffer must contain 16-bit values")

    timings: list[int] = []
    for index in range(0, len(output), 2):
        duration = int.from_bytes(output[index : index + 2], "little")
        if duration == 0:
            raise ValueError("The decoded Zosung timing buffer contains a zero duration")
        timings.append(duration if len(timings) % 2 == 0 else -duration)
    return timings


def _parse_frequency(value: Any, *, default: int | None = None) -> int:
    if value in (None, ""):
        if default is None:
            raise ValueError("A modulation frequency in hertz is required")
        return default
    try:
        frequency = int(value)
    except (TypeError, ValueError) as err:
        raise ValueError("The modulation frequency must be an integer") from err
    if frequency <= 0:
        raise ValueError("The modulation frequency must be greater than zero")
    return frequency


def _parse_raw_timings(payload: str) -> list[int]:
    tokens = [token for token in re.split(r"[\s,]+", payload.strip()) if token]
    if not tokens:
        raise ValueError("At least one raw timing is required")
    try:
        timings = [int(token, 0) for token in tokens]
    except ValueError as err:
        raise ValueError("Raw timings must be signed integer microseconds") from err
    if any(
        timing == 0 or (timing > 0) != (index % 2 == 0)
        for index, timing in enumerate(timings)
    ):
        raise ValueError("Raw timings must alternate positive pulse and negative space")
    return timings


def _parse_pronto(payload: str) -> RawTimingCommand:
    """Convert a learned Pronto Hex code to signed raw timings."""
    try:
        words = [int(token, 16) for token in payload.split()]
    except ValueError as err:
        raise ValueError("Pronto Hex must contain hexadecimal words") from err
    if len(words) < 4 or any(word < 0 or word > 0xFFFF for word in words):
        raise ValueError("Pronto Hex must contain a complete four-word header")
    if words[0] != 0:
        raise ValueError("Only learned 0000 Pronto Hex codes are supported")
    if words[1] == 0:
        raise ValueError("Pronto Hex frequency divisor must be greater than zero")

    pair_count = words[2] + words[3]
    if pair_count == 0 or len(words) != 4 + pair_count * 2:
        raise ValueError("Pronto Hex timing count does not match its header")

    timebase_us = words[1] * 0.241246
    timings = [
        round(duration * timebase_us) * (1 if index % 2 == 0 else -1)
        for index, duration in enumerate(words[4:])
    ]
    return RawTimingCommand(timings, round(1_000_000 / timebase_us))


def build_ir_command(
    command_format: str,
    payload: str,
    modulation_hz: Any = None,
) -> InfraredCommand:
    """Parse a stored command and return a native Home Assistant IR command."""
    payload = _strip_wrapping_quotes(payload)
    if command_format == FORMAT_PRONTO:
        return _parse_pronto(payload)
    if command_format == FORMAT_NEC:
        parts = payload.split(":")
        if len(parts) != 2:
            raise ValueError("NEC commands must use address:command format")
        try:
            address, command = (int(part.strip(), 0) for part in parts)
        except ValueError as err:
            raise ValueError("NEC address and command must be integers") from err
        return NECCommand(address=address, command=command)
    if command_format == FORMAT_RAW:
        return RawTimingCommand(
            _parse_raw_timings(payload),
            _parse_frequency(modulation_hz),
        )
    if command_format == FORMAT_TUYA_ZOSUNG:
        return RawTimingCommand(
            decode_tuya_zosung(payload),
            _parse_frequency(modulation_hz, default=DEFAULT_MODULATION_HZ),
        )
    raise ValueError(f"Unsupported IR command format: {command_format}")


def detect_command_format(payload: str, modulation_hz: Any = None) -> str:
    """Return the single supported format that parses the supplied signal."""
    if modulation_hz is None:
        modulation_hz = DEFAULT_MODULATION_HZ
    matches: list[str] = []
    for command_format in COMMAND_FORMATS:
        try:
            build_ir_command(command_format, payload, modulation_hz)
        except (TypeError, ValueError, KeyError):
            continue
        matches.append(command_format)

    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError("The signal matches multiple formats")
    raise ValueError("The signal format could not be detected")


def validate_command_record(record: dict[str, Any]) -> InfraredCommand:
    """Build and validate a command from a stored command record."""
    return build_ir_command(
        record["format"],
        record["payload"],
        record.get("modulation_hz"),
    )
