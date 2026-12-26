"""Async Python library for iQua2, MyIqua, and Hydrolink water softeners and shutoff valves."""

from .client import Iqua2Client, parse_ratelimit_policy
from .const import API_BASE_URLS, ApiRegion
from .exceptions import (
    Iqua2AuthError,
    Iqua2CommandError,
    Iqua2ConnectionError,
    Iqua2Error,
    Iqua2LoginCodeRequiredError,
    Iqua2RateLimitError,
)
from .models import (
    AuthTokens,
    CloudAlertItem,
    DeviceSetting,
    DeviceSettingOption,
    DeviceSnapshot,
    RegenerationEvent,
    ValveStatus,
    VolumeUnit,
    WaterShutoffValve,
    WaterTreatmentAlerts,
    WeightUnit,
    decode_ws_valve_value,
    parse_iso_datetime,
    redact_payload,
)

__version__ = "0.2.0"

__all__ = [
    "API_BASE_URLS",
    "ApiRegion",
    "AuthTokens",
    "CloudAlertItem",
    "DeviceSetting",
    "DeviceSettingOption",
    "DeviceSnapshot",
    "Iqua2AuthError",
    "Iqua2Client",
    "Iqua2CommandError",
    "Iqua2ConnectionError",
    "Iqua2Error",
    "Iqua2LoginCodeRequiredError",
    "Iqua2RateLimitError",
    "RegenerationEvent",
    "ValveStatus",
    "VolumeUnit",
    "WaterShutoffValve",
    "WaterTreatmentAlerts",
    "WeightUnit",
    "__version__",
    "decode_ws_valve_value",
    "parse_iso_datetime",
    "parse_ratelimit_policy",
    "redact_payload",
]
