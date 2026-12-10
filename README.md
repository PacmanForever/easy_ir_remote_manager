# Easy IR Remote Manager

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FPacmanForever%2Feasy_ir_remote_manager%2Fmain%2Fcustom_components%2Feasy_ir_remote_manager%2Fmanifest.json&query=%24.version&prefix=v&label=version)](https://github.com/PacmanForever/easy_ir_remote_manager/releases)
[![Unit Tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml/badge.svg?branch=main&job=unit&label=Unit%20Tests)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Component Tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml/badge.svg?branch=main&job=component&label=Component%20Tests)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![HACS Validation Tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hacs.yml/badge.svg?branch=main)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hacs.yml)
[![HA Validation Tests](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hassfest.yml/badge.svg?branch=main)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hassfest.yml)
[![License](https://img.shields.io/github/license/PacmanForever/easy_ir_remote_manager?label=GPLv3)](LICENSE)
[![Coverage](https://img.shields.io/badge/coverage-%3E%3D95%25-brightgreen)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FPacmanForever%2Feasy_ir_remote_manager%2Fmain%2Fdocs%2Fhome_assistant_compatibility.json&query=%24.tested_version&suffix=%20tested&label=home%20assistant&color=blue)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml)
[![Daily HA compatibility](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml/badge.svg?branch=main)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml)

Create named Home Assistant remotes, group commands by device, and send those commands through an existing native Infrared emitter. Your IR hardware may be connected to Home Assistant through MQTT, Zigbee2MQTT, ZHA, or another integration, provided that setup exposes a native `infrared.*` emitter entity.

## Requirements

- Home Assistant 2026.6.0 or newer.
- At least one IR device configured in Home Assistant through an integration that provides an emitter entity in the native `infrared` domain.

The `infrared` integration is a building block, not a device integration to add on its own. First set up a compatible IR device in Home Assistant; its device integration must create an `infrared.*` emitter entity. This can be through MQTT, Zigbee2MQTT, ZHA, or another setup, but this integration does not directly publish MQTT messages, call Zigbee2MQTT, or send ZHA commands. It cannot turn a device that is available only through a raw MQTT topic, Zigbee2MQTT action, or ZHA cluster into a native Infrared emitter. Select the existing emitter entity when configuring this integration.

## Installation

### Marketplace (formerly HACS)

1. In Home Assistant 2026.11 or newer, open **Settings** > **Marketplace**.
2. Search for **Easy IR Remote Manager** and select **Install**.
3. Complete the setup flow. If you close it, go to **Settings** > **Devices & services** > **Add integration** and search for **Easy IR Remote Manager**.

On Home Assistant 2026.10 or older, search for **Easy IR Remote Manager** in HACS.

### Manual

Copy `custom_components/easy_ir_remote_manager` into the `custom_components` directory of your Home Assistant configuration, then restart Home Assistant.

## Setup and catalog management

1. Configure your IR hardware in Home Assistant and confirm that it provides an emitter entity such as `infrared.living_room`.
2. Add **Easy IR Remote Manager** from **Settings > Devices & services > Add integration**.
3. Enter a remote name, an English entity ID key (for example `living_room`), and select the existing Infrared emitter.
4. Open the integration entry's options to add device groups and commands. You can rename or delete device groups, and add, edit, or delete their commands.

Multiple remotes may use the same emitter. Device IDs and command IDs are stable English keys; their display names can be localized or changed.

## Command input formats

These are the command representations this integration accepts and converts into Home Assistant Infrared commands. They are not a list of supported IR emitters or a guarantee that every emitter supports every command type.

| Input format | Value to enter | Conversion performed |
| --- | --- | --- |
| Learned Pronto Hex | A learned `0000` Pronto Hex string | Converts the carrier and pulse/space durations to modulation frequency and signed microsecond timings. |
| NEC | Address and command separated by a colon, e.g. `0x20:0x10` | Creates a native NEC command. |
| Raw timings | Signed microseconds, positive pulse then negative space, e.g. `9000 -4500 560 -560` | Sends the timings with the modulation frequency you specify. |
| Tuya/Zosung learned code | Base64 `key_code` from a Zosung-compatible device | Decodes the compressed timings and sends them as signed microsecond timings. |

Raw timings require a modulation frequency in hertz. The Tuya/Zosung format defaults to 38,000 Hz, matching Zigbee2MQTT's Zosung conversion; set the frequency explicitly when a different carrier is known. The Base64 code is decoded before transmission; it is not passed through as an opaque payload.

Pronto Hex codes must use the learned `0000` format; other Pronto types are rejected. The selected `infrared.*` emitter is responsible for transmitting the resulting native command.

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

This also works from scripts and other integrations that call the standard Remote action. The remote entity target selects the configured Infrared emitter; no transport-specific MQTT, Zigbee2MQTT, or ZHA action is needed.

Commands can also be deleted through `remote.delete_command`, using the same `device` and `command` IDs. Full catalog editing is available in the integration options.

## CI and tests

GitHub Actions uses the latest Python 3.14 patch release; Home Assistant 2026.6.0 requires Python 3.14.2 or newer. It installs the dependencies in `requirements-test.txt`. Unit and component tests run in separate jobs; their combined coverage requirement is 95%. HACS and Hassfest have independent validation workflows, and a daily workflow tests against the latest Home Assistant release. No local virtual environment is committed or required for CI.
