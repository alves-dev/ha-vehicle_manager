"""Register the authenticated Vehicle Manager panel."""
from homeassistant.components import panel_custom
from homeassistant.core import HomeAssistant

from .const import PANEL_ICON, PANEL_TITLE, PANEL_URL

PANEL_VERSION = "2026.12.0-10"
MODULE_URL = f"/vehicle_manager/vehicle-manager-panel.js?v={PANEL_VERSION}"

async def async_register_panel(hass: HomeAssistant) -> None:
    await panel_custom.async_register_panel(
        hass=hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="vehicle-manager-panel",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=MODULE_URL,
        embed_iframe=False,
        require_admin=True,
    )
