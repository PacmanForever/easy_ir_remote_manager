# Easy IR Remote Manager

[![Unit tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml/badge.svg?branch=main&job=unit)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Component tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml/badge.svg?branch=main&job=component)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![HACS validation](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hacs.yml/badge.svg?branch=main)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hacs.yml)
[![Hassfest validation](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hassfest.yml/badge.svg?branch=main)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hassfest.yml)
[![Home Assistant compatibility](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FPacmanForever%2Feasy_ir_remote_manager%2Fmain%2Fdocs%2Fhome_assistant_compatibility.json&query=%24.tested_version&suffix=%20tested&label=Home%20Assistant)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml)

Create named Home Assistant remotes, group commands by device, and send those commands through an existing native Infrared emitter. This integration does not communicate with MQTT, Zigbee2MQTT, or a specific manufacturer.

## Requirements

- Home Assistant 2026.6.0 or newer.
- At least one IR device configured in Home Assistant through an integration that provides an emitter entity in the native `infrared` domain.

The `infrared` integration is a building block, not a device integration to add on its own. First set up a compatible IR device in Home Assistant; its device integration usually creates the `infrared.*` emitter entity. Select that existing entity when configuring this integration. The integration uses Home Assistant's Infrared consumer API; it does not publish MQTT messages and cannot turn an MQTT-only IR device into a native Infrared emitter.

## Installation

### HACS

Add this repository as a custom integration repository in HACS, install **Easy IR Remote Manager**, and restart Home Assistant.

### Manual

Copy `custom_components/easy_ir_remote_manager` into the `custom_components` directory of your Home Assistant configuration, then restart Home Assistant.

## Setup and catalog management

1. Configure your IR hardware in Home Assistant and confirm that it provides an emitter entity such as `infrared.living_room`.
2. Add **Easy IR Remote Manager** from **Settings > Devices & services > Add integration**.
3. Enter a remote name, an English entity ID key (for example `living_room`), and select the existing Infrared emitter.
4. Open the integration entry's options to add device groups and commands. You can rename or delete device groups, and add, edit, or delete their commands.

Multiple remotes may use the same emitter. Device IDs and command IDs are stable English keys; their display names can be localized or changed.

Each command accepts one of these formats:

| Format | Payload |
| --- | --- |
| Pronto hex | A learned `0000` Pronto Hex string |
| NEC | Address and command separated by a colon, e.g. `0x20:0x10` |
| Raw timings | Signed microseconds, positive pulse then negative space, e.g. `9000 -4500 560 -560` |
| Tuya/Zosung learned code | Base64 `key_code` from a Zosung-compatible device |

Raw timings require a modulation frequency in hertz. The Tuya/Zosung format defaults to 38,000 Hz, matching Zigbee2MQTT's Zosung conversion; set the frequency explicitly when a different carrier is known. The Base64 code is decoded to signed timings and sent as a native Infrared command; it is not passed through as an opaque payload.

Pronto Hex codes must use the learned `0000` format. Their carrier and timings are converted to native modulation frequency and signed microsecond timings; other Pronto types are rejected.

## Automations and scripts

The remote entity supports Home Assistant's standard `remote.send_command` action. `device` is the device-group ID in this remote and `command` is a list of command IDs:

```yaml
action: remote.send_command
target:
  entity_id: remote.living_room
data:
  device: television
  command:
    - power
```

This also works from scripts and other integrations that call the standard Remote action. The remote entity target selects the configured Infrared emitter; no MQTT-specific action is needed.

Commands can also be deleted through `remote.delete_command`, using the same `device` and `command` IDs. Full catalog editing is available in the integration options.

## CI and tests

GitHub Actions uses the latest Python 3.14 patch release; Home Assistant 2026.6.0 requires Python 3.14.2 or newer. It installs the dependencies in `requirements-test.txt`. Unit and component tests run in separate jobs; their combined coverage requirement is 95%. HACS and Hassfest have independent validation workflows, and a daily workflow tests against the latest Home Assistant release. No local virtual environment is committed or required for CI.
