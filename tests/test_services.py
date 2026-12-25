"""Exercise the actual service handlers without sending hardware commands."""
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components import nuki_ng
from custom_components.nuki_ng.nuki import NukiCoordinator, NukiInterface


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = Mock()
        self.coord = AsyncMock()
        self.entry = SimpleNamespace(domain="nuki_ng", runtime_data=self.coord)
        self.hass.config_entries.async_get_entry.return_value = self.entry
        self.service = self.enterContext(patch.object(nuki_ng, "service"))
        self.extract = self.service.async_extract_config_entry_ids = AsyncMock(
            return_value={"entry"}
        )
        await nuki_ng.async_setup(self.hass, {})
        self.actions = {
            name: handler for (domain, name, handler), _ in
            self.hass.services.async_register.call_args_list if domain == "nuki_ng"
        }

    async def invoke(self, name, **data):
        call = SimpleNamespace(hass=self.hass, data=data)
        self.extract.reset_mock()
        await self.actions[name](call)
        self.extract.assert_awaited_once_with(call)

    async def test_four_services_use_service_call_only(self):
        await self.invoke("bridge_reboot")
        self.coord.do_reboot.assert_awaited_once_with()
        await self.invoke("bridge_fwupdate")
        self.coord.do_fwupdate.assert_awaited_once_with()
        await self.invoke("execute_action", action="lock")
        self.coord.action_for_devices.assert_awaited_once_with("lock")
        await self.invoke("bridge_delete_callback", command="http://ha.invalid/hook")
        self.coord.do_delete_callback.assert_awaited_once_with("http://ha.invalid/hook")

    async def test_yaml_alias(self):
        await self.invoke("bridge_delete_callback", callback="http://ha.invalid/old")
        self.coord.do_delete_callback.assert_awaited_once_with("http://ha.invalid/old")

    async def test_invalid_or_conflicting_urls_never_reach_bridge(self):
        for data in ({}, {"command": " "}, {"command": 42},
                     {"command": "http://a.invalid", "callback": "http://b.invalid"}):
            with self.subTest(data=data), self.assertRaises(ServiceValidationError):
                await self.invoke("bridge_delete_callback", **data)
        self.coord.do_delete_callback.assert_not_called()

    async def test_unrelated_entries_are_ignored(self):
        self.extract.return_value = {"other", "removed"}
        self.hass.config_entries.async_get_entry.side_effect = {
            "other": SimpleNamespace(domain="other", runtime_data=self.coord)
        }.get
        await self.invoke("bridge_reboot")
        self.coord.do_reboot.assert_not_called()

    async def test_bridge_errors_reach_caller(self):
        self.coord.do_delete_callback.side_effect = HomeAssistantError("Bridge offline")
        with self.assertRaises(HomeAssistantError):
            await self.invoke("bridge_delete_callback", command="http://ha.invalid/hook")

    async def test_remove_only_the_requested_callback(self):
        self.entry.runtime_data = object.__new__(NukiCoordinator)
        api = self.entry.runtime_data.api = NukiInterface(
            self.hass, bridge="bridge.invalid", token="test"
        )
        api._bridge_request = AsyncMock(side_effect=[
            {"callbacks": [{"url": "http://other.invalid", "id": 0},
                           {"url": "http://ha.invalid/hook", "id": 1}]},
            {"success": True},
        ])
        await self.invoke("bridge_delete_callback", command="http://ha.invalid/hook")
        self.assertEqual(
            [call.args for call in api._bridge_request.await_args_list],
            [("/callback/list",), ("/callback/remove", {"id": 1})],
        )
