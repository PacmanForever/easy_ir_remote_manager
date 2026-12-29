# Easy IR Remote Manager

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FPacmanForever%2Feasy_ir_remote_manager%2Fmain%2Fcustom_components%2Feasy_ir_remote_manager%2Fmanifest.json&query=%24.version&prefix=v&label=Version)](https://github.com/PacmanForever/easy_ir_remote_manager/releases)
[![Unit Tests](https://img.shields.io/github/actions/workflow/status/PacmanForever/easy_ir_remote_manager/tests.yml?branch=main&job=Unit%20tests&label=Unit%20Tests)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Component Tests](https://img.shields.io/github/actions/workflow/status/PacmanForever/easy_ir_remote_manager/tests.yml?branch=main&job=Component%20tests&label=Component%20Tests)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Marketplace Validation](https://img.shields.io/github/actions/workflow/status/PacmanForever/easy_ir_remote_manager/hacs.yml?branch=main&label=Marketplace%20Validation)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hacs.yml)
[![Hassfest Validation](https://img.shields.io/github/actions/workflow/status/PacmanForever/easy_ir_remote_manager/hassfest.yml?branch=main&label=Hassfest%20Validation)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/hassfest.yml)
[![License](https://img.shields.io/github/license/PacmanForever/easy_ir_remote_manager?label=License)](LICENSE)
[![Coverage](https://img.shields.io/badge/coverage-%3E%3D95%25-brightgreen?label=Coverage)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FPacmanForever%2Feasy_ir_remote_manager%2Fmain%2Fdocs%2Fhome_assistant_compatibility.json&query=%24.tested_version&suffix=%20tested&label=Home%20Assistant&color=blue)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml)
[![Daily Home Assistant Compatibility](https://img.shields.io/github/actions/workflow/status/PacmanForever/easy_ir_remote_manager/daily-ha.yml?branch=main&label=Daily%20Home%20Assistant%20Compatibility)](https://github.com/PacmanForever/easy_ir_remote_manager/actions/workflows/daily-ha.yml)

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
3. Choose **Local emitter**, enter a remote name, and select the existing Infrared emitter.
4. Add devices and their commands in the setup flow, or finish and add them later in the integration options.

Multiple remotes may use the same emitter. Home Assistant generates the remote entity ID. Add one device entry for each appliance you control, such as a television or air conditioner, then add that appliance's IR commands. Device and command keys are generated from their names and remain stable when renamed. Find these keys in the remote entity's `catalog` attribute under **Developer Tools > States** when using them in automations.

Each saved command also creates a Home Assistant button entity, named after its appliance and command, under the remote's virtual device. Press a button to test or send that command directly. The `remote` entity is kept out of the device controls because this integration does not map generic on/off controls to a specific appliance command. It remains available for `remote.send_command` automations and for sending multiple commands with repeats or delays.

Integration overview with two configured remotes:

![Easy IR Remote Manager integration page showing two configured remotes](docs/easy-ir-remote-manager-integration.png)

Device page showing the Television Power and Volume Up buttons without a generic remote toggle:

![Home Assistant device page with Television Power and Volume Up buttons and no remote toggle](docs/easy-ir-remote-manager-device.png)

These screenshots use Home Assistant's built-in `kitchen_sink` simulated emitter and example commands. They do not use physical IR hardware or transmit IR signals.

To look up the stable device and command keys, open **Developer Tools > States** and select the remote entity:

![Easy IR Remote Manager catalog attribute in Home Assistant Developer Tools](docs/easy-ir-remote-manager-catalog.png)

### Remote Home Assistant

To keep the catalog on one Home Assistant while using an emitter connected to another:

The setup flow asks which emitter type to use, then shows the steps for configuring Remote Home Assistant:

![Choose between a local emitter and a Remote Home Assistant emitter](docs/easy-ir-remote-manager-connection-type.png)

![Remote Home Assistant setup instructions in the configuration flow](docs/easy-ir-remote-manager-rha-setup.png)

The **remote HA** is the instance connected to the physical emitter. The **local HA** is the instance hosting the catalog and using the mirrored emitter.

1. Install this integration on both instances. On the instance with the emitter, configure at least one local remote so its `easy_ir_remote_manager.send_infrared` action is registered.
2. Connect the instances with Remote Home Assistant. On the catalog instance, allow the `infrared` domain or the emitter entity in its filters.
3. On the emitter instance, make sure `easy_ir_remote_manager.send_infrared` is available. On the catalog (destination) instance, reload the Remote Home Assistant integration to refresh its list of remote services. Then open **Settings > Devices & services > Integrations > Remote Home Assistant > Configure** (or the integration's options) and allow `easy_ir_remote_manager.send_infrared` under remote services. Remote Home Assistant applies the connection's configured service prefix to all forwarded services. For example, if that prefix is `remote_`, the proxy action is `easy_ir_remote_manager.remote_send_infrared`. Save the options; you do not need to create the proxy action manually.
4. Add an Easy IR Remote Manager remote on the local HA and choose **Remote emitter via Remote Home Assistant**. Select the mirrored emitter from the list. Its option shows the original entity ID, which is derived automatically from the entity prefix configured for that Remote Home Assistant connection. Then select the available proxy action from the list of prefixed Remote Home Assistant services.

The original entity ID may differ from the mirrored ID if Remote Home Assistant adds an entity prefix. The proxy action and original entity ID must refer to the same remote instance as the selected emitter. The connection and emitter instance must be available to transmit. Transmission errors from the proxied action are reported to the caller.

## Command input formats

Paste the signal and the integration detects and validates its format automatically. If it cannot identify one unambiguously, the form asks you to select the format manually. These are the command representations this integration accepts and converts into Home Assistant Infrared commands. They are not a list of supported IR emitters or a guarantee that every emitter supports every command type.

IR codes must be captured in advance using an IR transceiver that supports receiving, either the same device used for transmission or a separate one. Easy IR Remote Manager does not read or learn IR signals itself; it only accepts code data in the supported formats below and sends it through the configured emitter.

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

`remote.send_command` accepts a stable command ID or the command's current display name, matched without regard to capitalization. IDs are recommended for automations, since display names can be changed and duplicate display names are ambiguous.

## CI and tests

GitHub Actions uses the latest Python 3.14 patch release; Home Assistant 2026.6.0 requires Python 3.14.2 or newer. It installs the dependencies in `requirements-test.txt`. Unit and component tests run in separate jobs; their combined coverage requirement is 95%. HACS and Hassfest have independent validation workflows, and a daily workflow tests against the latest Home Assistant release. No local virtual environment is committed or required for CI.
