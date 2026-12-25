# Changelog

This file tracks the dclobato fork of [kvj/hass_nuki_ng](https://github.com/kvj/hass_nuki_ng), starting from upstream 0.5.5.

## [0.5.8](https://github.com/dclobato/hass_nuki_ng/releases/tag/0.5.8) — 2026-12-25

**Requires Home Assistant Core 2026.8.0 or later.** Check your Core version before updating. Restart Core after installing the package.

### Fixed

- Pass only the service call to `async_extract_config_entry_ids` for all four integration actions. Core 2026.10 removed support for the old argument list ([upstream #240](https://github.com/kvj/hass_nuki_ng/issues/240)).
- Read the documented `command` field in `bridge_delete_callback`. Existing YAML using `callback` still works. Empty and conflicting inputs fail before the Bridge receives a request.
- Await integration actions so that errors reach the caller.

### Changed

- Set the minimum Core version in `hacs.json`. Use registry IDs directly and remove the pre-2026.8 ownership and identifier fallbacks.
- Document installation, migration, physical button settings, action scope and troubleshooting in the [README](README.md).

## [0.5.7](https://github.com/dclobato/hass_nuki_ng/releases/tag/0.5.7) — 2026-12-25

- Added single- and double-press selectors for devices that expose the relevant Web API settings. Based on [rafal83's #242](https://github.com/kvj/hass_nuki_ng/pull/242).
- Migrate unambiguous legacy identifiers in place and allow manual removal of unused duplicates after checking references and metadata. Adapted from [Oponn4's #239](https://github.com/kvj/hass_nuki_ng/pull/239). Existing Web API identifiers are preserved.
- Serialize configuration writes and publish confirmed values without overwriting unrelated state received during the request.

## [0.5.6](https://github.com/dclobato/hass_nuki_ng/releases/tag/0.5.6) — 2026-12-25

- Serialize local Bridge requests and leave 250 ms between them. Retry transient read failures up to twice, with delays of 0.5 and 1 second. Commands receive one attempt. Preserve other clients' callbacks and remove duplicate copies of the integration's own URL ([upstream PR #249](https://github.com/kvj/hass_nuki_ng/pull/249)).
- Register parent devices before setting up entity platforms. Link the Bridge, locks, openers and authorization devices using Home Assistant registry IDs where supported.
- Derive the last activity and last unlock from one Web API log request per device. Keep the last valid history during transient failures ([upstream PR #250](https://github.com/kvj/hass_nuki_ng/pull/250)).
