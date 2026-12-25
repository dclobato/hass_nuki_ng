"""Registry migration and manual duplicate cleanup tests."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from custom_components.nuki_ng import registry_migration as migration
from custom_components.nuki_ng.constants import DOMAIN


def row(uid, namespace, key, **attrs):
    defaults = dict(
        id=uid, identifiers={(namespace, key)}, area_id=None, name_by_user=None,
        config_entry_id="entry", config_subentry_id=None, composite_device_id=None,
        labels=set(), via_device_id=None,
        disabled_by=None, connections=set(),
    )
    return SimpleNamespace(**{**defaults, **attrs})


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.hass = object()
        self.coordinator = SimpleNamespace(
            data={"devices": {42: {}}}, last_update_success=True,
            info_data=lambda: {"ids": {"hardwareId": 17}},
        )
        self.entry = self.coordinator.entry = SimpleNamespace(
            entry_id="entry", runtime_data=self.coordinator
        )
        self.old = row("old", "id", 42, area_id="entrance", labels={"a"})
        self.active = row("active", DOMAIN, 42, labels={"b"})
        self.web = row("web", "web_id", 42, via_device_id="active")
        self.rows = [self.old, self.active, self.web]
        self.registry = Mock(devices=self.rows)
        self.registry.async_update_device.side_effect = self.update
        self.dr = self.enterContext(patch.object(migration, "dr"))
        self.dr.async_get.return_value = self.registry
        self.dr.async_entries_for_config_entry.return_value = self.rows
        self.dr.async_entries_for_parent_device.return_value = []
        self.entities = self.enterContext(patch.object(migration, "er"))
        self.entities.async_entries_for_device.return_value = []
        self.automations = self.enterContext(patch.object(migration, "automation"))
        self.automations.automations_with_device.return_value = []
        self.scripts = self.enterContext(patch.object(migration, "script"))
        self.scripts.scripts_with_device.return_value = []

    def update(self, uid, **updates):
        target = next(item for item in self.rows if item.id == uid)
        for key, value in updates.items():
            setattr(target, "identifiers" if key == "new_identifiers" else key, value)
        return target

    def allow(self):
        return migration.allow_duplicate_removal(self.hass, self.entry, self.old)

    def test_five_rows_unchanged_until_manual_cleanup(self):
        self.rows.extend([row("oldbridge", "id", 17), row("bridge", DOMAIN, 17)])
        migration.migrate_identifiers(self.registry, self.coordinator)
        self.registry.async_update_device.assert_not_called()
        self.registry.async_remove_device.assert_not_called()
        self.assertEqual(self.web.identifiers, {("web_id", 42)})

    def test_unambiguous_rename_is_idempotent(self):
        self.rows.remove(self.active)
        for _ in range(2):
            migration.migrate_identifiers(self.registry, self.coordinator)
        self.registry.async_update_device.assert_called_once_with(
            "old", new_identifiers={(DOMAIN, 42)}
        )
        self.assertEqual(self.old.area_id, "entrance")

    def test_copy_metadata_before_allowing_explicit_removal(self):
        self.old.name_by_user = "Door"
        self.assertTrue(self.allow())
        self.assertEqual(self.active.area_id, "entrance")
        self.assertEqual(self.active.labels, {"a", "b"})
        self.assertEqual(self.active.name_by_user, "Door")
        self.registry.async_remove_device.assert_not_called()

    def test_conflicting_area(self):
        self.active.area_id = "kitchen"
        self.assertFalse(self.allow())
        self.registry.async_update_device.assert_not_called()

    def test_referenced_devices_are_protected(self):
        for fn in (
            self.entities.async_entries_for_device,
            self.dr.async_entries_for_parent_device,
            self.automations.automations_with_device,
            self.scripts.scripts_with_device,
        ):
            with self.subTest(fn=fn):
                fn.return_value = ["reference"]
                self.assertFalse(self.allow())
                fn.return_value = []
        self.assertTrue(self.entities.async_entries_for_device.call_args.kwargs[
            "include_disabled_entities"
        ])
        self.web.via_device_id = "old"
        self.assertFalse(self.allow())
        self.registry.async_update_device.assert_not_called()

    def test_never_remove_current_or_web_devices(self):
        for item in (self.active, self.web):
            self.assertFalse(migration.allow_duplicate_removal(self.hass, self.entry, item))

    def test_unavailable_or_ambiguous(self):
        self.coordinator.last_update_success = False
        self.assertFalse(self.allow())
        self.coordinator.last_update_success = True
        self.rows.append(row("more", DOMAIN, 42))
        self.assertFalse(self.allow())
        self.rows.remove(self.active)
        self.old.config_entry_id = "different"
        self.assertFalse(self.allow())

    def test_no_live_device_or_no_target(self):
        self.rows.remove(self.active)
        self.assertFalse(self.allow())
        self.coordinator.data["devices"].clear()
        migration.migrate_identifiers(self.registry, self.coordinator)
        self.registry.async_update_device.assert_not_called()

    def test_2026_8_registry_keys_and_no_child_helper(self):
        self.registry.devices = {row.id: row for row in self.rows}
        self.registry.async_get.side_effect = self.registry.devices.get
        del self.dr.async_entries_for_parent_device
        self.web.via_device_id = self.old.id
        self.assertFalse(self.allow())
        self.web.via_device_id = self.active.id
        self.assertTrue(self.allow())

    def test_subentry_is_not_migrated(self):
        self.old.config_subentry_id = "another"
        self.assertFalse(self.allow())
        self.rows.remove(self.active)
        migration.migrate_identifiers(self.registry, self.coordinator)
        self.registry.async_update_device.assert_not_called()

    def test_metadata_not_confirmed(self):
        self.registry.async_update_device.side_effect = lambda *args, **kw: self.active
        self.assertFalse(self.allow())
