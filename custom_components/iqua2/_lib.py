"""Import bridge preferring PyPI `aioiqua2` with vendored fallback for zero-friction HACS installs."""

from __future__ import annotations

try:
    from aioiqua2 import (  # type: ignore[import-not-found]
        ApiRegion,
        AuthTokens,
        CloudAlertItem,
        DeviceSetting,
        DeviceSnapshot,
        Iqua2AuthError,
        Iqua2Client,
        Iqua2CommandError,
        Iqua2ConnectionError,
        Iqua2Error,
        Iqua2LoginCodeRequiredError,
        Iqua2RateLimitError,
        RegenerationEvent,
        ValveStatus,
        VolumeUnit,
        WeightUnit,
        redact_payload,
    )
except ImportError:
    from .vendor.aioiqua2 import (
        ApiRegion,
        AuthTokens,
        CloudAlertItem,
        DeviceSetting,
        DeviceSnapshot,
        Iqua2AuthError,
        Iqua2Client,
        Iqua2CommandError,
        Iqua2ConnectionError,
        Iqua2Error,
        Iqua2LoginCodeRequiredError,
        Iqua2RateLimitError,
        RegenerationEvent,
        ValveStatus,
        VolumeUnit,
        WeightUnit,
        redact_payload,
    )

__all__ = [
    "ApiRegion",
    "AuthTokens",
    "CloudAlertItem",
    "DeviceSetting",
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
    "WeightUnit",
    "redact_payload",
]
