"""The addresses behind connecting a computer.

For the computer, which has no Home Assistant account: the scripts and the
installer, which hold nothing secret; the exchange of a one-time code for that
computer's credential; and the address its reporter posts to, which takes that
credential in the Authorization header. For the Computers page, administrators
only: the list, a new command and Disconnect.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from ipaddress import ip_address
from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.components.http.data_validator import RequestDataValidator
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.helpers.network import (
    NoURLAvailableError,
    get_url,
    is_cloud_connection,
)
from homeassistant.util.network import is_local

from . import connect, webhook
from .const import (
    CONF_AGENT,
    CONF_AGENT_PROGRAM,
    CONF_LOCAL_ONLY,
    DOMAIN,
)
from .programs import PROGRAM_OTHER

_LOGGER = logging.getLogger(__name__)

TEXT = "text/plain"
UNKNOWN = "Home Assistant does not know this computer. Connect it again"


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Register the views once; they answer while every entry is unloaded."""
    hass.http.register_view(
        ScriptView(connect.CONNECT_URL, "connect", windows=False),
    )
    hass.http.register_view(
        ScriptView(f"{connect.CONNECT_URL}.ps1", "connect", windows=True)
    )
    hass.http.register_view(
        ScriptView(connect.DISCONNECT_URL, "disconnect", windows=False)
    )
    hass.http.register_view(
        ScriptView(f"{connect.DISCONNECT_URL}.ps1", "disconnect", windows=True)
    )
    hass.http.register_view(InstallerView())
    hass.http.register_view(AgentsView())
    hass.http.register_view(ClaimView())
    hass.http.register_view(ReleaseView())
    hass.http.register_view(ReportView())
    hass.http.register_view(ComputersView())


def suggested_address(hass: HomeAssistant) -> str:
    """Where a computer reaches Home Assistant, empty when it knows no address."""
    try:
        return get_url(hass).rstrip("/")
    except NoURLAvailableError:
        return ""


def _agents(hass: HomeAssistant, preferred: str) -> list[dict[str, Any]]:
    """The agents a computer can report as."""
    return [
        {
            "id": entry.entry_id,
            "name": str(entry.data[CONF_AGENT]),
            "program": str(entry.data.get(CONF_AGENT_PROGRAM, PROGRAM_OTHER)),
            "preferred": str(entry.data[CONF_AGENT]) == preferred,
        }
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
    ]


class ScriptView(HomeAssistantView):
    """GET the script a pasted command runs."""

    requires_auth = False

    def __init__(self, url: str, action: str, *, windows: bool) -> None:
        self.url = url
        self.name = f"api:{DOMAIN}:{action}:{'windows' if windows else 'shell'}"
        self._action = action
        self._windows = windows

    async def get(self, request: web.Request) -> web.Response:
        code = request.query.get("code", "") if self._action == "connect" else ""
        if not connect.HOST_RE.fullmatch(request.host) or (
            self._action == "connect" and not connect.CODE_RE.fullmatch(code)
        ):
            return web.Response(
                text="copy the whole command from the Computers page\n",
                status=HTTPStatus.BAD_REQUEST,
            )
        files = await request.app[KEY_HASS].async_add_executor_job(connect.files)
        text = connect.script(
            files.powershell if self._windows else files.shell,
            # A proxy in front may not say that it speaks https, so the command does.
            f"{'https' if 'https' in request.query else 'http'}://{request.host}",
            self._action,
            code,
        )
        return web.Response(text=text, content_type=TEXT)


class InstallerView(HomeAssistantView):
    """GET the installer, the same for everyone."""

    url = f"{connect.CONNECT_URL}.pyz"
    name = f"api:{DOMAIN}:installer"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        files = await request.app[KEY_HASS].async_add_executor_job(connect.files)
        return web.Response(body=files.payload, content_type="application/zip")


CODE = vol.All(str, vol.Match(rf"^{connect.CODE_RE.pattern}$"))


class AgentsView(HomeAssistantView):
    """POST a code, which stays usable, with the credential of a computer that has
    one: the agents it can report as, for the installer to show before it asks."""

    url = f"{connect.CONNECT_URL}/agents"
    name = f"api:{DOMAIN}:connect:agents"
    requires_auth = False

    @RequestDataValidator(vol.Schema({vol.Required("code"): CODE}))
    async def post(self, request: web.Request, data: dict[str, Any]) -> web.Response:
        hass = request.app[KEY_HASS]
        shared = connect.async_get(hass)
        code = data["code"]
        known = shared.computers.identify(request.headers.get("Authorization"))
        if known is None and (
            refused := shared.codes.check(code, request.remote or "", use=False)
        ):
            return self.json({"error": refused}, HTTPStatus.FORBIDDEN)
        # An old command repairs a computer and moves it to no other agent.
        preferred = shared.codes.agent if shared.codes.is_out(code) else ""
        return self.json(
            {"agents": _agents(hass, preferred), "connected": known is not None}
        )


class ClaimView(HomeAssistantView):
    """POST the code and the computer's name: its credential, answered once."""

    url = f"{connect.CONNECT_URL}/claim"
    name = f"api:{DOMAIN}:connect:claim"
    requires_auth = False

    @RequestDataValidator(
        vol.Schema({vol.Required("code"): CODE, vol.Required("name"): vol.All(str)})
    )
    async def post(self, request: web.Request, data: dict[str, Any]) -> web.Response:
        shared = connect.async_get(request.app[KEY_HASS])
        refused = shared.codes.check(data["code"], request.remote or "", use=True)
        if refused:
            return self.json({"error": refused}, HTTPStatus.FORBIDDEN)
        name, token = await shared.computers.async_add(data["name"])
        _LOGGER.info("Computer %s connected", name)
        return self.json({"name": name, "token": token})


class ReleaseView(HomeAssistantView):
    """POST with a computer's credential: it ends."""

    url = f"{connect.CONNECT_URL}/release"
    name = f"api:{DOMAIN}:connect:release"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        computers = connect.async_get(request.app[KEY_HASS]).computers
        key = computers.identify(request.headers.get("Authorization"))
        if key is None:
            return self.json({"error": UNKNOWN}, HTTPStatus.UNAUTHORIZED)
        name = await computers.async_remove(key)
        _LOGGER.info("Computer %s disconnected itself", name)
        return self.json({"disconnected": name})


class ReportView(HomeAssistantView):
    """What the agent's webhook does, for a connected computer."""

    url = f"/api/{DOMAIN}/report/{{entry_id}}"
    name = f"api:{DOMAIN}:report"
    requires_auth = False

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        return await self._answer(request, entry_id)

    async def post(self, request: web.Request, entry_id: str) -> web.Response:
        return await self._answer(request, entry_id)

    async def _answer(self, request: web.Request, entry_id: str) -> web.Response:
        hass = request.app[KEY_HASS]
        computers = connect.async_get(hass).computers
        if computers.identify(request.headers.get("Authorization")) is None:
            return self.json({"error": UNKNOWN}, HTTPStatus.UNAUTHORIZED)
        entry = next(
            (
                entry
                for entry in hass.config_entries.async_loaded_entries(DOMAIN)
                if entry.entry_id == entry_id
            ),
            None,
        )
        if entry is None:
            return self.json(
                {"error": "this agent is not loaded"}, HTTPStatus.NOT_FOUND
            )
        if entry.options.get(CONF_LOCAL_ONLY, False) and not _is_local(hass, request):
            return self.json(
                {"error": "this agent answers only the local network"},
                HTTPStatus.FORBIDDEN,
            )
        return await webhook.async_answer(entry, request)


def _is_local(hass: HomeAssistant, request: web.Request) -> bool:
    if is_cloud_connection(hass):
        return False
    try:
        return is_local(ip_address(request.remote or ""))
    except ValueError:
        return False


NEW = vol.Schema({vol.Required("action"): "new", vol.Required("address"): str})
DISCONNECT = vol.Schema({vol.Required("action"): "disconnect", vol.Required("id"): str})


class ComputersView(HomeAssistantView):
    """The Computers page: the list, a new command, and Disconnect."""

    url = f"/api/{DOMAIN}/computers"
    name = f"api:{DOMAIN}:computers"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Administrators only.", HTTPStatus.FORBIDDEN)
        return self._page(request.app[KEY_HASS])

    @RequestDataValidator(vol.Schema(vol.Any(NEW, DISCONNECT)))
    async def post(self, request: web.Request, data: dict[str, Any]) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Administrators only.", HTTPStatus.FORBIDDEN)
        hass = request.app[KEY_HASS]
        shared = connect.async_get(hass)
        if data["action"] == "new":
            if (address := connect.clean_address(data["address"])) is None:
                return self.json_message(
                    "Enter an address such as http://ha.example.com:8123.",
                    HTTPStatus.BAD_REQUEST,
                )
            shared.codes.new(address)
        else:
            await shared.computers.async_remove(data["id"])
        return self._page(hass)

    def _page(self, hass: HomeAssistant) -> web.Response:
        """The one-time code is the only secret here."""
        shared = connect.async_get(hass)
        current = shared.codes.current()
        address = shared.codes.address if current else suggested_address(hass)
        commands = connect.connect_commands(address, current[0]) if current else None
        ending = connect.disconnect_commands(address)
        return self.json(
            {
                "address": address,
                "minutes": connect.CODE_MINUTES,
                "until": current[1] if current else None,
                "connect": commands and [commands.shell, commands.powershell],
                "disconnect": [ending.shell, ending.powershell],
                "computers": shared.computers.rows(),
            }
        )
