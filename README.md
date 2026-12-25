# Nuki Lock for Home Assistant

[Latest release](https://github.com/dclobato/hass_nuki_ng/releases/latest) · [Changelog](CHANGELOG.md) · [Upstream project](https://github.com/kvj/hass_nuki_ng)

This community fork connects Nuki Smart Locks and Openers to Home Assistant through a local Nuki Bridge, the Nuki Web API, or both. It keeps the upstream integration domain, `nuki_ng`. Starting with **0.5.8**, this fork requires **Home Assistant Core 2026.8.0 or later**.

The fork adds serialized Bridge requests, bounded retries for reads, callback cleanup, device registry migration and configuration controls for the physical button. The [changelog](CHANGELOG.md) describes the differences from upstream 0.5.5.

## Install or update

**Already using this fork?** Back up Home Assistant, update **Nuki Lock (dclobato)** in HACS or Marketplace, then restart Home Assistant Core. Your existing **Nuki Lock** entry holds the configuration. Avoid creating a second entry.

### New installation

1. Copy the repository URL `https://github.com/dclobato/hass_nuki_ng`.
2. In **Marketplace**, open **Browse → Menu → Custom repositories → Add from link**. In **HACS**, open **Custom repositories**, paste the URL and select **Integration** if prompted.
3. Install **Nuki Lock (dclobato)** and restart Home Assistant Core.
4. Open **Settings → Devices & services → Add integration** and search for **Nuki Lock**. The built-in **Nuki** integration is a separate project.
5. Choose a connection mode below. After setup, open the device page and check the reported state before enabling automations.

### Switching from the upstream repository

Both repositories install into `custom_components/nuki_ng`. Use one installation source at a time. Adding the fork to the catalog alone does not transfer ownership of that directory.

1. Make a restorable backup that includes Home Assistant settings and custom components. Record your device and entity IDs and check that you can recover the required tokens.
2. Add the fork as a custom repository and verify that the intended version appears. If the installer offers to **delete** your configured integration entry, cancel that operation to preserve existing IDs.
3. On Marketplace versions that detect manually moved packages, move the old `nuki_ng` directory to a backup location **outside** `custom_components`. Keep Core running. Reload the **Marketplace** integration and confirm that the old package is no longer marked installed.
4. Install the fork, verify the installation succeeded, then restart Core. If the old package still owns the directory or installation fails, restore the original directory before restarting. Keep the backup until you have verified your devices, automations and callbacks.

This procedure was checked on Core 2026.12.3 with Marketplace. Other installers may track ownership differently.

## Configure a connection

| Mode | Required settings | How it works |
| --- | --- | --- |
| Bridge | Bridge address, Bridge token and local Home Assistant URL | Local commands and polling, plus a webhook for state changes |
| Web API | Nuki Web API token | Cloud commands and polling. Available features depend on the device and account permissions |
| Hybrid | Both sets of credentials | Commands go through the Bridge. The Web API supplies additional settings, history and authorizations |

**Bridge.** Enable the Bridge HTTP API in the Nuki app. Enter a hostname or IP address, optionally followed by a port, such as `bridge.example:8080`. The default port is 8080. Check the address suggested by discovery. The Bridge must also be able to reach Home Assistant at the local HTTP URL, for example `http://homeassistant.local:8123`. The setup flow rejects HTTPS callback URLs. Keep this traffic on a trusted local network.

**Web API.** Enable Nuki Web for your device, then generate an API token in [Nuki Web](https://web.nuki.io/). Store it securely. Web history and authorization controls depend on the data returned by the account.

**Polling.** The default interval is 30 seconds. The setup form accepts 10–600 seconds. A callback can update the state between polls. In hybrid mode, a Bridge outage can still affect availability.

## Devices and controls

Available entities depend on the model, the connection mode and the fields returned during setup. Find your actual entity IDs under **Settings → Devices & services → Entities**.

| Device | Examples |
| --- | --- |
| Bridge | Connected, Bridge Callback Set, firmware versions, reboot and firmware update buttons |
| Smart Lock | Lock control, door and lock states, battery, RSSI, keypad battery warning and auto lock |
| Opener | Ring action, ring suppression, Ring to Open and Continuous Mode |
| Nuki Web API | Authorization switches for supported apps, keypads and access codes |

**Physical button.** The single-press and double-press selectors appear independently when the Web API reports supported action codes. Choices include Intelligent, Unlock, Lock, Unlatch, Lock 'n' Go, Show status and No action. Changing a selector changes what the physical button does. The integration waits for a successful write before publishing a new value.

**History.** Last Log and Last Unlock user share one Web API request per device per poll. During an outage the previous values may be stale. If no history is available at setup, the corresponding sensors may be absent.

### Duplicate devices after upgrading

Older versions could register a lock or Bridge twice. The fork migrates unambiguous legacy identifiers in place and preserves Web API identifiers. **It never deletes duplicates at startup.**

If you find an empty legacy device, verify its active counterpart and check dashboards, templates and automations for references to the old device ID. Only then request removal from the device page. The integration checks for entities (including disabled ones), linked devices, automation and script references, and conflicting names or areas. It copies compatible area, name and label metadata to the surviving device. If the checks fail, leave both devices in place and investigate the conflict.

## Actions

For **one device**, target its entity with `lock.lock`, `lock.unlock` or `lock.open`. On a Smart Lock, opening retracts the latch. On an Opener, opening activates the electric strike.

The following automation sends a notification if the lock stays unavailable for two minutes. Replace the example entity ID with your own.

```yaml
alias: Notify when the front door lock is unavailable
triggers:
  - trigger: state
    entity_id: lock.nuki_front_door_lock
    to: "unavailable"
    for: "00:02:00"
actions:
  - action: persistent_notification.create
    data:
      title: Nuki Lock
      message: Home Assistant has lost contact with the front door lock.
mode: single
```

To lock just that door, use this action in a script or automation.

```yaml
action: lock.lock
target:
  entity_id: lock.nuki_front_door_lock
```

### Integration actions

Choose a device from the intended integration entry in **Developer tools → Actions**. Bridge actions require a local Bridge.

| Action | Effect and input |
| --- | --- |
| `nuki_ng.bridge_reboot` | Reboots the Bridge for the selected entry |
| `nuki_ng.bridge_fwupdate` | Requests a Bridge firmware update |
| `nuki_ng.bridge_delete_callback` | Set `data.command` to the exact callback URL. The previous YAML field `callback` is also accepted. Conflicting values are rejected |
| `nuki_ng.execute_action` | Set `data.action` to a supported operation. It runs on **every lock and opener in each targeted entry**, even when the target is one device |

Read registered callback URLs from the **Bridge Callback Set** attributes. Removing the integration's own URL is temporary because the next successful callback check can register it again. Treat callback URLs as secrets.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| All Bridge entities become unavailable | Compare Bridge connectivity and Core logs. Local reads of `/info`, `/list` and `/callback/list` get up to two retries on transient failures. Commands are never retried by the integration |
| State changes only appear after polling | Check the local Home Assistant URL and routing from the Bridge. Inspect callback slots for stale URLs. The integration preserves other clients' registrations |
| History stops changing | Check Nuki Web availability and account permissions. The integration logs the first failure and recovery for each outage |
| Update is missing | Check the repository owner, installed Core version and latest release. Refresh repository information and verify that you selected the fork |

Search the Core logs for `nuki_ng`. Before sharing diagnostics, remove API tokens, callback URLs, identifiers, addresses and access history.

## Development

The default branch, [`hacs`](https://github.com/dclobato/hass_nuki_ng/tree/hacs), contains the distributed integration. The `main` branch tracks upstream. Create development branches from `hacs` and review the diff against it.

From the repository root in a Home Assistant Core development environment with its dependencies installed, run the isolated tests with the following command.

```sh
python -m unittest discover -s tests -v
```

The tests mock network calls. For hardware testing, use a separate test device or a simulated Bridge. A second Home Assistant instance connected to a production Bridge can change its callback registrations.

## Credits and license

Based on [kvj/hass_nuki_ng](https://github.com/kvj/hass_nuki_ng) by Konstantin and contributors. Thanks to [Oponn4](https://github.com/kvj/hass_nuki_ng/pull/239) for the registry migration work and [rafal83](https://github.com/kvj/hass_nuki_ng/pull/242) for the button selectors. Distributed under the [MIT License](LICENSE).
