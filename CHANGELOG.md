# Easy IR Remote Manager changelog

## 0.2.10

- Keep the generic remote entity available for automations without showing an unsupported on/off control on the command device.
- Update the device screenshot to show the command buttons without the generic remote toggle.

## 0.2.9

- Add manufacturer and model metadata to the configured remote device and its command buttons.

## 0.2.8

- Show configured remotes as on when available, clarifying that this indicates readiness to send commands and not the state of the controlled appliance.

## 0.2.7

- Accept command display names without regard to capitalization when sending commands.
- Report an error when a display name matches multiple commands.

## 0.2.6

- Combine command name and signal editing into a single form.

## 0.2.5

- Detect and validate infrared command formats automatically, with manual format selection when detection is inconclusive.
- Simplify command entry and document the supported formats and modulation defaults.

## 0.2.4

- Detect mirrored emitters from multiple Remote Home Assistant connections without relying on entity registry config-entry IDs.
- Clarify the missing-emitter message and keep component tests compatible with recent Home Assistant DeviceInfo changes.

## 0.2.3

- Select mirrored emitters with their original IDs derived from the associated Remote Home Assistant connection, supporting multiple remote instances.
- Clarify local and remote Home Assistant terminology in setup documentation and translations.

## 0.2.2

- Clarify signal input instructions and support format-specific payload forms correctly.
- Fix Pronto setup so it does not request a separate modulation frequency.

## 0.2.1

- Select from available Remote Home Assistant proxy actions and clarify remote emitter setup.
- Classify the integration as a device and prefix configured remotes with "Control IR".

## 0.2.0

- Add an optional Remote Home Assistant proxy transport while preserving local remotes.
- Let Home Assistant generate remote entity IDs and generate internal appliance and command keys automatically.
- Allow creating devices and their commands during initial setup.
- Add one testable Home Assistant button entity per saved command under each remote device.
- Remove stale command buttons when commands are deleted or during integration setup.
- Clarify localized setup text and the integration's add button.

## 0.1.3

- Publish the agreed diagonal remote icon with two buttons and three cyan infrared arcs.

## 0.1.2

- Package integration translations in the location Home Assistant loads, so the missing-emitter message is localized.

## 0.1.0

- Add configurable named remotes with device groups and reusable IR commands.
- Send commands through Home Assistant's native Infrared emitter API and Remote actions.
- Support Pronto Hex, NEC, signed raw timings, and Tuya/Zosung Base64 learned codes.
- Add Catalan, Spanish, and English translations.
