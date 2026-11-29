"""The sidebar panel: a web component this integration serves, for administrators."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http.server import StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import (
    PANEL_ELEMENT,
    PANEL_ICON,
    PANEL_MODULE,
    PANEL_TITLE,
    PANEL_URL,
    STATIC_URL,
    VERSION,
)

FRONTEND = Path(__file__).parent / "frontend"


async def async_setup_static(hass: HomeAssistant) -> None:
    """Serve the panel's files. Called once, from async_setup."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND), cache_headers=False)]
    )


async def async_register(hass: HomeAssistant) -> None:
    """Add the panel, once however many entries are loaded."""
    if frontend.async_panel_exists(hass, PANEL_URL):
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        # The version busts the browser's copy after an update.
        module_url=f"{STATIC_URL}/{PANEL_MODULE}?v={VERSION}",
        require_admin=True,
    )


@callback
def async_remove(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
