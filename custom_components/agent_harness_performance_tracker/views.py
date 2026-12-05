"""The dashboard's read-only data: every loaded agent's figures, for administrators.

Nothing here writes a store or changes an entry. The reply holds figures and the
labels the reporter sent (agent, harness version, model, denial class), which are
untrusted text for the page to show as text. It never holds a webhook id, a run
note, a harness manifest or a setting.
"""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util import dt as dt_util

from . import dashboard
from .const import CONF_AGENT, CONF_AGENT_PROGRAM, DASHBOARD_URL, DOMAIN
from .programs import PROGRAM_OTHER

PARAM_RANGE = "range"


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Register the view. It answers, with no agents, while every entry is unloaded."""
    hass.http.register_view(DashboardView())


class DashboardView(HomeAssistantView):
    """GET the figures behind the panel: `?range=all|30d|90d`, default all."""

    url = DASHBOARD_URL
    name = f"api:{DOMAIN}:dashboard"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Administrators only.", HTTPStatus.FORBIDDEN)
        range_key = request.query.get(PARAM_RANGE, dashboard.RANGE_ALL)
        if range_key not in dashboard.RANGES:
            return self.json_message(
                f"range must be one of {', '.join(dashboard.RANGES)}.",
                HTTPStatus.BAD_REQUEST,
            )
        hass = request.app[KEY_HASS]
        now = dt_util.utcnow()
        tz = dt_util.get_time_zone(hass.config.time_zone) or dt_util.UTC
        agents = [
            dashboard.agent_payload(
                entry_id=entry.entry_id,
                name=str(entry.data[CONF_AGENT]),
                program=str(entry.data.get(CONF_AGENT_PROGRAM, PROGRAM_OTHER)),
                runs=entry.runtime_data.store.runs,
                issues=(
                    entry.runtime_data.store.issues
                    if entry.runtime_data.store.harness_report is not None
                    or entry.runtime_data.store.issues
                    else None
                ),
                tz=tz,
                now=now,
                range_key=range_key,
                snapshot=entry.runtime_data.coordinator.data,
            )
            for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        ]
        return self.json(
            {
                "generated_at": now.isoformat(),
                "timezone": str(tz),
                "range": range_key,
                "agents": agents,
            }
        )
