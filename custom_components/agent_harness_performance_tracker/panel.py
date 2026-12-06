"""The sidebar panel: a web component this integration serves, for administrators."""

from __future__ import annotations

from hashlib import sha256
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
)

FRONTEND = Path(__file__).parent / "frontend"


def _asset_revision() -> str:
    digest = sha256()
    for path in (PANEL_MODULE, "airgap-theme/theme.css"):
        digest.update(sha256((FRONTEND / path).read_bytes()).digest())
    return digest.hexdigest()[:16]


async def async_setup_static(hass: HomeAssistant) -> None:
    """Serve the panel's files. Called once, from async_setup."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND), cache_headers=False)]
    )


async def async_register(hass: HomeAssistant) -> None:
    """Add the panel, once however many entries are loaded."""
    revision = await hass.async_add_executor_job(_asset_revision)
    if frontend.async_panel_exists(hass, PANEL_URL):
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=f"{PANEL_ELEMENT}-{revision}",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        # A loaded page can retain both a module and its custom element.
        module_url=f"{STATIC_URL}/{PANEL_MODULE}?rev={revision}",
        require_admin=True,
    )


@callback
def async_remove(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
