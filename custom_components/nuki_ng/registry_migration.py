"""Conservative adaptation of Oponn4's kvj/hass_nuki_ng PR #239.

Keep the Web API identifier. Only the user can initiate duplicate removal.
"""
from homeassistant.components import automation, script
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .constants import DOMAIN


def _owned(device, entry_id):
    """Exclude shared devices and devices belonging to another subentry."""
    if getattr(device, "config_subentry_id", None) is not None:
        return False
    if hasattr(device, "config_entry_id"):
        return device.config_entry_id == entry_id
    return device.config_entries == {entry_id}


def _live_ids(coordinator):
    ids = set(coordinator.data["devices"])
    bridge_id = coordinator.info_data().get("ids", {}).get("hardwareId")
    if bridge_id:
        ids.add(bridge_id)
    ids.discard(None)
    return ids


def _legacy_id(device):
    if len(device.identifiers) == 1:
        namespace, value = next(iter(device.identifiers))
        if namespace == "id":
            return value
    return None


def migrate_identifiers(registry, coordinator):
    """Rename only unambiguous live parents in place, before registration."""
    entry_id = coordinator.entry.entry_id
    devices = dr.async_entries_for_config_entry(registry, entry_id)
    live = _live_ids(coordinator)
    for device in devices:
        key = _legacy_id(device)
        if key not in live or not _owned(device, entry_id):
            continue
        current = (DOMAIN, key)
        if any(current in other.identifiers for other in devices):
            continue
        if not hasattr(registry, "async_get_device_by_identifier"):
            # Before 2026.8 identifier uniqueness was global.
            if registry.async_get_device(identifiers={current}) is not None:
                continue
        registry.async_update_device(device.id, new_identifiers={current})


def _has_references(hass, registry, device):
    if er.async_entries_for_device(
        er.async_get(hass), device.id, include_disabled_entities=True
    ):
        return True
    if getattr(device, "composite_device_id", None):
        return True
    if hasattr(dr, "async_entries_for_parent_device") and dr.async_entries_for_parent_device(
        registry, device.id
    ):
        return True
    for other in registry.devices:
        # Older Core versions iterate keys instead of entries.
        if isinstance(other, str):
            other = registry.async_get(other)
        if other is not None and other.via_device_id == device.id:
            return True
    return bool(
        automation.automations_with_device(hass, device.id)
        or script.scripts_with_device(hass, device.id)
    )


def allow_duplicate_removal(hass, entry, device):
    """Handle an explicit UI removal. Core performs the actual deletion."""
    key = _legacy_id(device)
    coordinator = entry.runtime_data
    if (
        not coordinator
        or not coordinator.data
        or not coordinator.last_update_success
        or key not in _live_ids(coordinator)
        or not _owned(device, entry.entry_id)
        or device.connections
        or device.disabled_by is not None
    ):
        return False

    registry = dr.async_get(hass)
    matches = [
        other for other in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if other.identifiers == {(DOMAIN, key)} and _owned(other, entry.entry_id)
    ]
    if len(matches) != 1 or _has_references(hass, registry, device):
        return False
    target = matches[0]
    if target.disabled_by is not None or target.id == device.id:
        return False

    updates = {}
    for field in ("area_id", "name_by_user"):
        old, new = getattr(device, field), getattr(target, field)
        if old is not None and old != new:
            if new is not None:
                return False
            updates[field] = old
    labels = getattr(device, "labels", set())
    if labels - getattr(target, "labels", set()):
        updates["labels"] = labels | target.labels
    if updates:
        updated = registry.async_update_device(target.id, **updates)
        if not updated or any(getattr(updated, k) != v for k, v in updates.items()):
            return False
    return True
