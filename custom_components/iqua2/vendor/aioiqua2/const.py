"""Constants for the aioiqua2 library."""

from __future__ import annotations

from enum import StrEnum


class ApiRegion(StrEnum):
    """Supported EcoWater / iQua IoT cloud regions."""

    IQUA2 = "iqua2"
    MYIQUA = "myiqua"
    HYDROLINK_US = "hydrolink_us"
    HYDROLINK_EU = "hydrolink_eu"


API_BASE_URLS: dict[ApiRegion, str] = {
    ApiRegion.IQUA2: "https://api.iqua2.com/v1",
    ApiRegion.MYIQUA: "https://api.myiquaapp.com/v1",
    ApiRegion.HYDROLINK_US: "https://api.hydrolinkhome.com/v1",
    ApiRegion.HYDROLINK_EU: "https://api.hydrolinkhome.eu/v1",
}

WEB_APP_ORIGINS: dict[ApiRegion, str] = {
    ApiRegion.IQUA2: "https://app.iqua2.com",
    ApiRegion.MYIQUA: "https://app.myiquaapp.com",
    ApiRegion.HYDROLINK_US: "https://app.hydrolinkhome.com",
    ApiRegion.HYDROLINK_EU: "https://app.hydrolinkhome.eu",
}

DEFAULT_REFRESH_HOURS = 720  # 30 days
DEFAULT_REQUEST_TIMEOUT = 20.0
WEBSOCKET_URI_TTL_SECONDS = 240.0  # Server expires live URIs at 300s

# Real-time WebSocket property for the shutoff valve uses inverted integer encoding:
# 0 = valve open (water not shut off), 1 = valve closed (water shut off).
# Any other value (e.g. spurious counter spikes emitted mid-transition) must be ignored.
WS_VALVE_PROPERTY = "water_shutoff_valve"
WS_VALVE_VALUE_MAP: dict[int, str] = {
    0: "open",
    1: "close",
}

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "refresh_token",
        "password",
        "email",
        "serial_number",
        "product_serial_number",
        "thing_name",
        "dsn",
        "wifi_ssid",
        "wifi_ssid_name",
        "street",
        "address",
        "postal_code",
        "zip",
        "phone",
        "latitude",
        "longitude",
        "user",
    }
)
