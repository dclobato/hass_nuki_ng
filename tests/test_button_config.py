"""Button configuration and confirmed-write regression tests."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import requests

from custom_components.nuki_ng import nuki, select


class ConfigTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        coord = self.coord = object.__new__(nuki.NukiCoordinator)
        coord._config_lock = asyncio.Lock()
        coord.data = {"devices": {42: {
            "webId": 75, "deviceType": 0,
            "advancedConfig": {"singleButtonPressAction": 1, "doubleButtonPressAction": 0},
        }}}
        coord.api = Mock()
        coord.api.web_update_config = AsyncMock()
        coord.async_set_updated_data = Mock(side_effect=lambda value: setattr(coord, "data", value))

    def config(self):
        return self.coord.device_data(42)["advancedConfig"]

    async def write(self, **changes):
        await self.coord.update_config(42, "advancedConfig", changes)

    async def selects(self):
        entities = []
        await select.async_setup_entry(None, SimpleNamespace(runtime_data=self.coord), entities.extend)
        return entities

    async def test_both_controls_and_mapping(self):
        single, double = await self.selects()
        self.assertNotEqual(single.unique_id, double.unique_id)
        self.assertEqual(single.current_option, "Intelligent")
        self.assertEqual(double.current_option, "No action")
        self.assertEqual(len(single.options), 7)
        await double.async_select_option("Show status")
        self.coord.api.web_update_config.assert_awaited_once_with(
            75, "advancedConfig", {"singleButtonPressAction": 1, "doubleButtonPressAction": 6}
        )
        self.assertEqual(double.current_option, "Show status")

    async def test_unsupported_fields(self):
        self.config().pop("singleButtonPressAction")
        self.assertEqual(len(await self.selects()), 1)
        for invalid in (None, 100, "3", False, [], {}):
            self.config()["doubleButtonPressAction"] = invalid
            self.assertEqual(await self.selects(), [])

    async def test_unknown_action_never_sent(self):
        single, _ = await self.selects()
        with self.assertRaises(ValueError):
            await single.async_select_option("Unknown")
        self.coord.api.web_update_config.assert_not_called()

    async def test_failure_never_changes_local_state(self):
        before = self.config()
        self.coord.api.web_update_config.side_effect = nuki.HomeAssistantError("rejected")
        with self.assertRaises(nuki.HomeAssistantError):
            await self.write(singleButtonPressAction=2)
        self.assertIs(before, self.config())
        self.assertEqual(before["singleButtonPressAction"], 1)
        self.coord.async_set_updated_data.assert_not_called()

    async def test_preserve_newer_snapshot(self):
        before = self.config()

        async def during_post(*args):
            self.assertEqual(self.config()["singleButtonPressAction"], 1)
            self.coord.data = {"devices": {42: {
                "webId": 75, "lastKnownState": {"state": 1},
                "advancedConfig": {"doubleButtonPressAction": 4},
            }}}

        self.coord.api.web_update_config.side_effect = during_post
        await self.write(singleButtonPressAction=3)
        self.assertEqual(self.config(), {"singleButtonPressAction": 3, "doubleButtonPressAction": 4})
        self.assertEqual(self.coord.device_data(42)["lastKnownState"], {"state": 1})
        self.assertEqual(before["singleButtonPressAction"], 1)

    async def test_removed_device_not_resurrected(self):
        self.coord.api.web_update_config.side_effect = lambda *a: self.coord.data["devices"].clear()
        await self.write(singleButtonPressAction=3)
        self.coord.async_set_updated_data.assert_not_called()

    async def test_concurrent_writes_use_confirmed_snapshot(self):
        async def send(*args):
            await asyncio.sleep(0)

        self.coord.api.web_update_config.side_effect = send
        await asyncio.gather(
            self.write(singleButtonPressAction=2), self.write(doubleButtonPressAction=3)
        )
        sent = self.coord.api.web_update_config.await_args_list
        self.assertEqual(sent[1].args[2], {"singleButtonPressAction": 2, "doubleButtonPressAction": 3})
        self.assertEqual(sent[1].args[2], self.config())

    async def test_unavailable_section(self):
        self.coord.device_data(42)["advancedConfig"] = None
        with self.assertRaises(nuki.HomeAssistantError):
            await self.write(singleButtonPressAction=2)
        self.coord.api.web_update_config.assert_not_called()

    async def test_http_responses(self):
        async def executor(job):
            return job()

        api = nuki.NukiInterface(SimpleNamespace(async_add_executor_job=executor), web_token="test")
        with patch.object(nuki.requests, "post") as post:
            post.return_value = Mock(status_code=204, content=b"")
            await api.web_update_config(42, "config", {})
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            for status in (302, 401, 500, 200):
                post.return_value = Mock(status_code=status, content=b"{}")
                post.return_value.json.return_value = {"success": False}
                with self.assertRaises(nuki.HomeAssistantError):
                    await api.web_update_config(42, "config", {})
            post.side_effect = requests.Timeout()
            with self.assertRaises(nuki.HomeAssistantError):
                await api.web_update_config(42, "config", {})
            self.assertEqual(post.call_count, 6)
