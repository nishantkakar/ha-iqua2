"""Constants for the iQua2 Water Softener & Shutoff Valve integration."""

from __future__ import annotations

from homeassistant.const import Platform

from ._lib import ApiRegion

DOMAIN = "iqua2"

CONF_REGION = "region"
CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_USER_ID = "user_id"
CONF_SCAN_INTERVAL_MINUTES = "scan_interval_minutes"
CONF_LIVE_STREAM_SECONDS = "live_stream_seconds"

DEFAULT_SCAN_INTERVAL_MINUTES = 5
MIN_SCAN_INTERVAL_MINUTES = 1
MAX_SCAN_INTERVAL_MINUTES = 60

DEFAULT_LIVE_STREAM_SECONDS = 300
SETTINGS_REFRESH_EVERY_N_POLLS = 6  # Refresh /settings every ~30 minutes

REGION_LABELS: dict[str, str] = {
    ApiRegion.IQUA2.value: "iQua2 — Whirlpool / EcoWater / Rheem / NorthStar (app.iqua2.com)",
    ApiRegion.MYIQUA.value: "MyIqua — Europe / Viessmann Aquahome (api.myiquaapp.com)",
    ApiRegion.HYDROLINK_US.value: "Hydrolink Home — Americas (app.hydrolinkhome.com)",
    ApiRegion.HYDROLINK_EU.value: "Hydrolink Home — Europe (app.hydrolinkhome.eu)",
}

PLATFORMS: list[Platform] = [
    Platform.VALVE,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.SELECT,
]
