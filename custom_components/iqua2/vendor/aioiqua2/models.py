"""Typed data models for aioiqua2."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from .const import SENSITIVE_KEYS, WS_VALVE_PROPERTY, WS_VALVE_VALUE_MAP

GALLONS_TO_LITERS = 3.785411784
POUNDS_TO_KG = 0.45359237


class ValveStatus(StrEnum):
    """Reported statuses of the whole-house water shutoff valve."""

    OPEN = "open"
    CLOSED = "close"
    MANUAL = "manual"
    NOT_INSTALLED = "not_installed"
    UNKNOWN = "unknown"
    ERROR = "error"


class VolumeUnit(StrEnum):
    """Preferred volume unit configured on the softener."""

    GALLONS = "gallons"
    LITERS = "liters"


class WeightUnit(StrEnum):
    """Preferred weight unit configured on the softener."""

    POUNDS = "pounds"
    KILOGRAMS = "kilograms"


@dataclass(slots=True)
class WaterShutoffValve:
    """State and capabilities of the integrated whole-house water shutoff valve."""

    is_installed: bool = False
    status: ValveStatus = ValveStatus.NOT_INSTALLED
    is_moving: bool = False
    manual_override: bool | None = None
    error_code: str | None = None
    auto_shutoff_supported: bool = False
    auto_shutoff_features: list[str] = field(default_factory=list)
    available_actions: list[str] = field(default_factory=list)

    @property
    def is_closed(self) -> bool | None:
        """Return True if closed, False if open, or None if indeterminate/error/manual."""
        if self.status == ValveStatus.CLOSED:
            return True
        if self.status == ValveStatus.OPEN:
            return False
        return None

    @property
    def has_error(self) -> bool:
        """Return True when the valve reports an error state or switch fault."""
        return self.status == ValveStatus.ERROR or bool(self.error_code)


@dataclass(slots=True)
class CloudAlertItem:
    """Notification item returned by `GET /devices/{id}/alerts`."""

    alert_id: str
    alert_type: str
    title: str
    message: str
    level: str
    timestamp: datetime | None
    is_read: bool


@dataclass(slots=True)
class RegenerationEvent:
    """Historical regeneration cycle returned by `GET /devices/{id}/regeneration-events`."""

    event_id: str
    start_time: datetime | None
    end_time: datetime | None

    @property
    def duration_seconds(self) -> int | None:
        """Return elapsed duration of this regeneration cycle in seconds."""
        if self.start_time and self.end_time and self.end_time >= self.start_time:
            return int((self.end_time - self.start_time).total_seconds())
        return None


@dataclass(slots=True)
class WaterTreatmentAlerts:
    """Alert flags reported by the softener."""

    alert_badge_count: int = 0
    flow_monitor_alert: bool = False
    floor_leak_detector_alert: bool = False
    low_salt_alert: bool = False
    excessive_water_use_alert: bool = False
    resin_alert: bool = False
    water_to_drain_alert: bool = False
    error_code_alert: bool = False
    alarm_is_beeping: bool = False
    service_reminder_alert: bool = False
    water_shutoff_valve_alert: bool = False
    connection_alert: bool = False
    error_codes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DeviceSettingOption:
    """Selectable option for a device setting."""

    value: str
    label: str


@dataclass(slots=True)
class DeviceSetting:
    """Configurable device setting returned by GET /devices/{id}/settings."""

    name: str
    label: str
    component_type: str
    current_value: Any
    description: str | None = None
    options: list[DeviceSettingOption] = field(default_factory=list)
    min_value: float | None = None
    max_value: float | None = None
    step: float | None = None


@dataclass(slots=True)
class AuthTokens:
    """JWT access and refresh tokens for an iQua2 session."""

    access_token: str
    refresh_token: str | None = None
    user_id: str | None = None
    expires_at: float | None = None


def parse_iso_datetime(val: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    if not val or not isinstance(val, str):
        return None
    try:
        cleaned = val.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        return None


def _extract_unit_value(
    prop: dict[str, Any] | None,
    target_units: tuple[str, ...],
) -> float | None:
    """Extract a specific unit conversion value from a property dictionary."""
    if not isinstance(prop, dict):
        return None
    target_lower = tuple(u.lower() for u in target_units)
    uconv = prop.get("unit_conversions")
    if isinstance(uconv, list):
        for item in uconv:
            if isinstance(item, dict) and str(item.get("unit", "")).lower() in target_lower:
                val = item.get("value")
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    return float(val)
    conv_unit = str(prop.get("converted_units") or "").lower()
    if conv_unit in target_lower:
        val = prop.get("converted_value")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
    return None


def _num(value: Any, default: float | None = None) -> float | None:
    if isinstance(value, bool) or value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int | None = None) -> int | None:
    if isinstance(value, bool) or value is None:
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def decode_ws_valve_value(value: Any) -> ValveStatus | None:
    """Decode real-time WebSocket `water_shutoff_valve` property safely.

    Ignores spurious counter spikes emitted by EcoWater firmware during transitions.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        int_val = int(value)
    except (TypeError, ValueError):
        return None
    mapped = WS_VALVE_VALUE_MAP.get(int_val)
    return ValveStatus(mapped) if mapped else None


def redact_payload(data: Any) -> Any:
    """Recursively redact PII, credentials, tokens, and serials for safe diagnostics."""
    if isinstance(data, dict):
        result: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = k.lower()
            if key_lower in SENSITIVE_KEYS or any(
                s in key_lower for s in ("token", "password", "serial", "ssid", "dsn")
            ):
                result[k] = "***REDACTED***"
            else:
                result[k] = redact_payload(v)
        return result
    if isinstance(data, list):
        return [redact_payload(item) for item in data]
    return data


@dataclass(slots=True)
class DeviceSnapshot:
    """Normalized telemetry, valve status, alerts, and settings for a water softener."""

    device_id: str
    serial_number: str | None
    product_serial_number: str | None
    nickname: str
    manufacturer: str
    model: str
    part_number: str | None
    firmware_version: str | None
    wifi_firmware_version: str | None
    system_type: str
    is_online: bool
    preferred_volume_unit: VolumeUnit
    preferred_weight_unit: WeightUnit

    # Flow & Water Usage (always available in both Imperial & Metric)
    current_water_flow_gpm: float
    current_water_flow_lpm: float
    peak_water_flow_gpm: float | None
    peak_water_flow_lpm: float | None
    water_used_today_gal: float
    water_used_today_l: float
    avg_daily_use_gal: float
    avg_daily_use_l: float
    total_water_used_gal: float
    total_water_used_l: float
    treated_water_available_gal: float
    treated_water_available_l: float
    capacity_remaining_percent: float | None

    # Salt & Hardness
    salt_monitoring_enabled: bool
    salt_level_percent: float | None
    salt_level_tenths: float | None
    out_of_salt_days: int | None
    estimated_out_of_salt_at: datetime | None
    hardness_gpg: int | None
    total_salt_used_lbs: float | None
    total_salt_used_kg: float | None
    avg_salt_per_regen_lbs: float | None
    avg_salt_per_regen_kg: float | None
    rock_removed_since_regen_lbs: float | None
    rock_removed_since_regen_kg: float | None
    total_rock_removed_lbs: float | None
    total_rock_removed_kg: float | None

    # Regeneration & Diagnostics
    regeneration_status: str
    recharge_state: str
    can_regenerate: bool
    can_schedule_regeneration: bool
    regeneration_time_remaining_secs: int
    current_media_valve_state: str | None
    total_regenerations: int | None
    manual_regenerations: int | None
    days_since_last_regeneration: int | None
    last_regeneration_at: datetime | None
    last_regeneration_event: RegenerationEvent | None
    avg_days_between_regenerations: float | None
    days_in_operation: int | None
    power_outage_count: int | None
    wifi_rssi_dbm: int | None
    aux_control_type: int | None

    # Whole-house Shutoff Valve & Alerts
    water_shutoff_valve: WaterShutoffValve
    alerts: WaterTreatmentAlerts
    unread_alerts_count: int = 0
    unread_alerts: list[CloudAlertItem] = field(default_factory=list)
    settings: dict[str, DeviceSetting] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    raw_device: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_regenerating(self) -> bool:
        """Return True if a regeneration/recharge cycle is currently running."""
        return (
            self.regeneration_status == "regenerating"
            or self.recharge_state == "regenerating"
            or self.regeneration_time_remaining_secs > 0
        )

    @property
    def is_regeneration_scheduled(self) -> bool:
        """Return True if a regeneration is queued for the next recharge time."""
        return self.regeneration_status == "scheduled" or self.recharge_state == "scheduled"

    def redacted_diagnostics(self) -> dict[str, Any]:
        """Return a PII-redacted dictionary suitable for Home Assistant diagnostics."""
        return redact_payload(self.raw_device)

    @classmethod
    def from_api(
        cls,
        device: dict[str, Any],
        settings_payload: dict[str, Any] | None = None,
        realtime_overrides: dict[str, dict[str, Any]] | None = None,
        latest_regen_event: RegenerationEvent | None = None,
        unread_alerts_total: int | None = None,
        unread_alerts: list[CloudAlertItem] | None = None,
        now_utc: datetime | None = None,
    ) -> DeviceSnapshot:
        """Construct a normalized DeviceSnapshot from raw `/detail-or-summary` JSON."""
        ref_now = now_utc or datetime.now(tz=UTC)
        today_midnight_utc = ref_now.replace(hour=0, minute=0, second=0, microsecond=0)

        props: dict[str, dict[str, Any]] = dict(device.get("properties") or {})
        if realtime_overrides:
            for pname, pdata in realtime_overrides.items():
                if pname == WS_VALVE_PROPERTY and decode_ws_valve_value(pdata.get("value")) is None:
                    continue
                merged = dict(props.get(pname) or {})
                merged["value"] = pdata.get("value")
                if "converted_value" in pdata:
                    merged["converted_value"] = pdata["converted_value"]
                elif isinstance(pdata.get("converted_property"), dict):
                    merged["converted_value"] = pdata["converted_property"].get("value")
                    if pdata["converted_property"].get("unit"):
                        merged["converted_units"] = pdata["converted_property"]["unit"]
                props[pname] = merged

        wt: dict[str, Any] = (device.get("enriched_data") or {}).get("water_treatment") or {}

        def pval(key: str, default: Any = None) -> Any:
            item = props.get(key)
            if isinstance(item, dict) and "value" in item:
                return item["value"]
            return default

        # Manufacturer & Model detection
        model_str = str(wt.get("model") or pval("model_description") or "Smart Water Softener").strip()
        sales_channel = str(pval("sales_channel") or "").strip()
        if sales_channel:
            manufacturer = sales_channel
        else:
            manufacturer = "EcoWater Systems"
            for brand in (
                "Whirlpool",
                "Rheem",
                "NorthStar",
                "Morton",
                "Kenmore",
                "Viessmann",
                "Aquahome",
                "EcoWater",
            ):
                if brand.lower() in model_str.lower():
                    manufacturer = brand
                    break

        nickname = str(device.get("nickname") or pval("nickname") or model_str).strip()
        if nickname.lower() == "device":
            nickname = model_str

        part_number = str(pval("top_level_part_number") or "").strip() or None
        firmware = str(wt.get("control_version") or pval("base_software_version") or "").strip() or None
        wifi_fw = str(wt.get("wifi_module_version") or pval("esp_software_part_number") or "").strip() or None

        vol_unit = VolumeUnit.LITERS if _int(pval("volume_unit_enum"), 0) == 1 else VolumeUnit.GALLONS
        wt_unit = WeightUnit.KILOGRAMS if _int(pval("weight_unit_enum"), 0) == 1 else WeightUnit.POUNDS

        # Flow rate (GPM & L/min)
        flow_prop = props.get("current_water_flow_gpm")
        flow_gpm = (
            _extract_unit_value(flow_prop, ("gpm", "gallons/min"))
            if flow_prop
            else None
        )
        if flow_gpm is None:
            flow_gpm = _num(pval("current_water_flow_gpm"), 0.0) or 0.0
        flow_lpm = _extract_unit_value(flow_prop, ("liters/min", "l/min", "lpm"))
        if flow_lpm is None:
            flow_lpm = round(flow_gpm * GALLONS_TO_LITERS, 3)

        peak_prop = props.get("peak_water_flow_gpm")
        peak_gpm = _extract_unit_value(peak_prop, ("gpm",))
        if peak_gpm is None:
            peak_gpm = _num(pval("peak_water_flow_gpm"))
        peak_lpm = _extract_unit_value(peak_prop, ("liters/min", "l/min"))
        if peak_lpm is None and peak_gpm is not None:
            peak_lpm = round(peak_gpm * GALLONS_TO_LITERS, 3)

        # Water used today
        today_prop = props.get("gallons_used_today")
        today_gal = _extract_unit_value(today_prop, ("gallons", "gallon", "gal"))
        if today_gal is None:
            today_gal = _num(wt.get("gallons_used_today"))
        if today_gal is None:
            today_gal = _num(pval("gallons_used_today"), 0.0) or 0.0
        today_l = _extract_unit_value(today_prop, ("liters", "liter", "l"))
        if today_l is None:
            today_l = round(today_gal * GALLONS_TO_LITERS, 2)

        # Average daily usage
        avg_prop = props.get("avg_daily_use_gals")
        avg_gal = _extract_unit_value(avg_prop, ("gallons", "gallon", "gal"))
        if avg_gal is None:
            avg_gal = _num(pval("avg_daily_use_gals"), 0.0) or 0.0
        avg_l = _extract_unit_value(avg_prop, ("liters", "liter", "l"))
        if avg_l is None:
            avg_l = round(avg_gal * GALLONS_TO_LITERS, 2)

        # Total water used (monotonic lifetime counter for HA Water/Energy Dashboard)
        tot_prop = props.get("total_outlet_water_gals") or props.get("water_counter_gals")
        tot_gal = _extract_unit_value(tot_prop, ("gallons", "gallon", "gal"))
        tot_l = _extract_unit_value(tot_prop, ("liters", "liter", "l"))
        wt_tot = wt.get("total_water_used")
        if isinstance(wt_tot, dict):
            wt_val = _num(wt_tot.get("value"))
            wt_units = str(wt_tot.get("units") or "").lower()
            if wt_val is not None:
                if "liter" in wt_units and tot_l is None:
                    tot_l = wt_val
                elif "gal" in wt_units and tot_gal is None:
                    tot_gal = wt_val
        if tot_gal is None:
            tot_gal = _num(pval("total_outlet_water_gals"), 0.0) or 0.0
        if tot_l is None:
            tot_l = round(tot_gal * GALLONS_TO_LITERS, 2)

        # Treated water available
        avail_prop = props.get("treated_water_avail_gals")
        avail_gal = _extract_unit_value(avail_prop, ("gallons", "gallon", "gal"))
        avail_l = _extract_unit_value(avail_prop, ("liters", "liter", "l"))
        wt_avail = wt.get("treated_water_available")
        if isinstance(wt_avail, dict):
            wt_val = _num(wt_avail.get("value"))
            wt_units = str(wt_avail.get("units") or "").lower()
            if wt_val is not None:
                if "liter" in wt_units and avail_l is None:
                    avail_l = wt_val
                elif "gal" in wt_units and avail_gal is None:
                    avail_gal = wt_val
        if avail_gal is None:
            avail_gal = _num(pval("treated_water_avail_gals"), 0.0) or 0.0
        if avail_l is None:
            avail_l = round(avail_gal * GALLONS_TO_LITERS, 2)

        # Capacity remaining (API reports tenths of a percent, e.g., 875 -> 87.5%)
        cap_raw = _num(pval("capacity_remaining_percent"))
        cap_pct = round(cap_raw / 10.0, 1) if cap_raw is not None else None

        # Salt level (handle nested WaterTreatmentSaltLevel object + flat fallback)
        salt_obj = wt.get("salt_level") if isinstance(wt.get("salt_level"), dict) else {}
        salt_monitoring = bool(
            salt_obj.get("monitoring_enabled", _int(pval("salt_monitor_enum"), 1) == 1)
        )
        salt_pct = _num(salt_obj.get("salt_level_percent"))
        if salt_pct is None:
            salt_pct = _num(wt.get("salt_level_percent"))
        salt_tenths_raw = _num(pval("salt_level_tenths"))
        salt_eighths = round(salt_tenths_raw / 10.0, 1) if salt_tenths_raw is not None else None

        out_of_salt_days = _int(pval("out_of_salt_estimate_days"))
        # Floored to midnight UTC so timestamp sensors do not jitter on every poll
        estimated_out_of_salt_at = (
            today_midnight_utc + timedelta(days=out_of_salt_days)
            if out_of_salt_days is not None and out_of_salt_days >= 0
            else None
        )

        # Salt mass & rock removed
        tot_salt_prop = props.get("total_salt_use_lbs")
        tot_salt_lbs = _extract_unit_value(tot_salt_prop, ("pounds", "lbs"))
        if tot_salt_lbs is None:
            tot_salt_lbs = _num(pval("total_salt_use_lbs"))
        tot_salt_kg = _extract_unit_value(tot_salt_prop, ("kilograms", "kg"))
        if tot_salt_kg is None and tot_salt_lbs is not None:
            tot_salt_kg = round(tot_salt_lbs * POUNDS_TO_KG, 2)

        avg_salt_prop = props.get("avg_salt_per_regen_lbs")
        avg_salt_raw_lbs = _extract_unit_value(avg_salt_prop, ("pounds", "lbs"))
        if avg_salt_raw_lbs is None:
            avg_salt_raw_lbs = _num(pval("avg_salt_per_regen_lbs"))
        avg_salt_lbs = round(avg_salt_raw_lbs / 1000.0, 3) if avg_salt_raw_lbs is not None else None
        avg_salt_raw_kg = _extract_unit_value(avg_salt_prop, ("kilograms", "kg"))
        avg_salt_kg = (
            round(avg_salt_raw_kg / 1000.0, 3)
            if avg_salt_raw_kg is not None
            else (round(avg_salt_lbs * POUNDS_TO_KG, 3) if avg_salt_lbs is not None else None)
        )

        rock_since_prop = props.get("rock_removed_since_rech_lbs")
        rock_since_raw = _extract_unit_value(rock_since_prop, ("pounds", "lbs"))
        if rock_since_raw is None:
            rock_since_raw = _num(pval("rock_removed_since_rech_lbs"))
        rock_since_lbs = (
            round(rock_since_raw / 1000.0, 3) if rock_since_raw is not None else None
        )
        rock_since_kg = (
            round(rock_since_lbs * POUNDS_TO_KG, 3) if rock_since_lbs is not None else None
        )

        tot_rock_prop = props.get("total_rock_removed_lbs")
        tot_rock_lbs = _extract_unit_value(tot_rock_prop, ("pounds", "lbs"))
        if tot_rock_lbs is None:
            tot_rock_lbs = _num(pval("total_rock_removed_lbs"))
        tot_rock_kg = _extract_unit_value(tot_rock_prop, ("kilograms", "kg"))
        if tot_rock_kg is None and tot_rock_lbs is not None:
            tot_rock_kg = round(tot_rock_lbs * POUNDS_TO_KG, 2)

        # Regeneration & Diagnostics
        regen_obj = wt.get("regeneration") if isinstance(wt.get("regeneration"), dict) else {}
        recharge_obj = wt.get("recharge") if isinstance(wt.get("recharge"), dict) else {}
        regen_status = str(
            regen_obj.get("regeneration_status") or wt.get("regeneration_status") or "none"
        )
        recharge_state = str(recharge_obj.get("state") or "ready")
        can_regen = bool(recharge_obj.get("can_recharge", regen_obj.get("can_recharge", True)))
        can_sched = bool(recharge_obj.get("can_schedule", regen_obj.get("can_schedule", True)))
        rem_secs = (
            _int(recharge_obj.get("time_remaining_seconds"))
            or _int(pval("regen_time_rem_secs"), 0)
            or 0
        )
        media_valve_state = recharge_obj.get("current_valve_state")

        days_since_last_regen = (
            _int(wt.get("days_since_last_recharge"))
            if wt.get("days_since_last_recharge") is not None
            else _int(pval("days_since_last_regen"))
        )

        # Prefer exact UTC timestamp from `/regeneration-events`; fallback to floored day offset
        last_regen_at: datetime | None = None
        if latest_regen_event and (latest_regen_event.end_time or latest_regen_event.start_time):
            last_regen_at = latest_regen_event.end_time or latest_regen_event.start_time
        elif days_since_last_regen is not None and days_since_last_regen >= 0:
            last_regen_at = today_midnight_utc - timedelta(days=days_since_last_regen)

        avg_days_raw = _num(pval("avg_days_between_regens"))
        avg_days_regen = round(avg_days_raw / 100.0, 2) if avg_days_raw is not None else None

        # Water Shutoff Valve
        wsov_block = (
            wt.get("water_shutoff_valve")
            if isinstance(wt.get("water_shutoff_valve"), dict)
            else {}
        )
        wsov_installed = bool(
            wsov_block.get("is_installed")
            or ("wsov" in (wt.get("features") or []))
            or (_int(pval("wsov_installed"), 0) == 1)
        )
        raw_status = str(wsov_block.get("status") or "").lower()
        try:
            valve_status = ValveStatus(raw_status)
        except ValueError:
            valve_status = ValveStatus.NOT_INSTALLED if not wsov_installed else ValveStatus.UNKNOWN

        if (
            realtime_overrides
            and WS_VALVE_PROPERTY in realtime_overrides
            and valve_status != ValveStatus.ERROR
        ):
            rt_valve = decode_ws_valve_value(realtime_overrides[WS_VALVE_PROPERTY].get("value"))
            if rt_valve is not None:
                valve_status = rt_valve

        wsov_actions: list[str] = []
        ui_actions = (wsov_block.get("ui") or {}).get("actions") or []
        for act in ui_actions:
            if isinstance(act, dict) and isinstance(act.get("command"), dict):
                action_name = act["command"].get("action")
                if action_name:
                    wsov_actions.append(str(action_name))

        valve = WaterShutoffValve(
            is_installed=wsov_installed,
            status=valve_status,
            is_moving=bool(wsov_block.get("is_moving", False)),
            manual_override=wsov_block.get("manual_override"),
            error_code=wsov_block.get("error_code"),
            auto_shutoff_supported=bool(wsov_block.get("auto_shutoff_supported", False)),
            auto_shutoff_features=list(wsov_block.get("auto_shutoff_features") or []),
            available_actions=wsov_actions,
        )

        # Alerts
        wt_status = (
            wt.get("water_treatment_status")
            if isinstance(wt.get("water_treatment_status"), dict)
            else {}
        )
        badge_count = _int(wt_status.get("alert_badge_count"), 0) or 0
        alerts = WaterTreatmentAlerts(
            alert_badge_count=badge_count,
            flow_monitor_alert=bool(
                wt_status.get("flow_monitor_alert", _int(pval("flow_monitor_alert"), 0) == 1)
            ),
            floor_leak_detector_alert=bool(_int(pval("floor_leak_detector_alert"), 0) == 1),
            low_salt_alert=bool(
                wt_status.get("salt_level_alert", _int(pval("low_salt_alert"), 0) == 1)
            ),
            excessive_water_use_alert=bool(
                wt_status.get("water_usage_alert", _int(pval("excessive_water_use_alert"), 0) == 1)
            ),
            resin_alert=bool(
                wt_status.get("resin_alert", _int(pval("resin_alert"), 0) == 1)
            ),
            water_to_drain_alert=bool(wt_status.get("water_to_drain_alert", False)),
            error_code_alert=bool(
                wt_status.get("error_code_alert", _int(pval("error_code_alert"), 0) == 1)
            ),
            alarm_is_beeping=bool(wt_status.get("alarm_is_beeping", False)),
            service_reminder_alert=bool(
                wt_status.get("service_reminder_alert", _int(pval("service_reminder_alert"), 0) == 1)
            ),
            water_shutoff_valve_alert=bool(
                _int(pval("water_shutoff_valve_alert"), 0) == 1
                or _int(pval("wsov_error_code_alert"), 0) == 1
                or valve.has_error
            ),
            connection_alert=bool(wt_status.get("connection_alert", False)),
            error_codes=[str(c) for c in (wt_status.get("error_codes") or [])],
        )

        # Settings
        parsed_settings: dict[str, DeviceSetting] = {}
        raw_settings_list = (settings_payload or {}).get("settings") or []
        for s_item in raw_settings_list:
            if not isinstance(s_item, dict) or not s_item.get("name"):
                continue
            sname = str(s_item["name"])
            rules = s_item.get("rules") or {}
            sel_opts = (rules.get("select_rules") or {}).get("options") or []
            num_rules = rules.get("number_rules") or {}
            parsed_settings[sname] = DeviceSetting(
                name=sname,
                label=str(s_item.get("label") or sname),
                component_type=str(s_item.get("component_type") or "text"),
                current_value=s_item.get("current_value"),
                description=s_item.get("description"),
                options=[
                    DeviceSettingOption(value=str(o.get("value")), label=str(o.get("label")))
                    for o in sel_opts
                    if isinstance(o, dict) and o.get("value") is not None
                ],
                min_value=_num(num_rules.get("min")),
                max_value=_num(num_rules.get("max")),
                step=_num(num_rules.get("step")),
            )

        is_online = bool(device.get("is_online", pval("_internal_is_online", True)))
        effective_unread_count = (
            unread_alerts_total if unread_alerts_total is not None else badge_count
        )

        return cls(
            device_id=str(device["id"]),
            serial_number=str(device.get("serial_number") or pval("serial_number") or "") or None,
            product_serial_number=str(pval("product_serial_number") or "") or None,
            nickname=nickname,
            manufacturer=manufacturer,
            model=model_str,
            part_number=part_number,
            firmware_version=firmware,
            wifi_firmware_version=wifi_fw,
            system_type=str(
                device.get("system_type_display") or device.get("system_type") or "Water Softener"
            ),
            is_online=is_online,
            preferred_volume_unit=vol_unit,
            preferred_weight_unit=wt_unit,
            current_water_flow_gpm=flow_gpm,
            current_water_flow_lpm=flow_lpm,
            peak_water_flow_gpm=peak_gpm,
            peak_water_flow_lpm=peak_lpm,
            water_used_today_gal=today_gal,
            water_used_today_l=today_l,
            avg_daily_use_gal=avg_gal,
            avg_daily_use_l=avg_l,
            total_water_used_gal=tot_gal,
            total_water_used_l=tot_l,
            treated_water_available_gal=avail_gal,
            treated_water_available_l=avail_l,
            capacity_remaining_percent=cap_pct,
            salt_monitoring_enabled=salt_monitoring,
            salt_level_percent=salt_pct,
            salt_level_tenths=salt_eighths,
            out_of_salt_days=out_of_salt_days,
            estimated_out_of_salt_at=estimated_out_of_salt_at,
            hardness_gpg=_int(pval("hardness_grains")),
            total_salt_used_lbs=tot_salt_lbs,
            total_salt_used_kg=tot_salt_kg,
            avg_salt_per_regen_lbs=avg_salt_lbs,
            avg_salt_per_regen_kg=avg_salt_kg,
            rock_removed_since_regen_lbs=rock_since_lbs,
            rock_removed_since_regen_kg=rock_since_kg,
            total_rock_removed_lbs=tot_rock_lbs,
            total_rock_removed_kg=tot_rock_kg,
            regeneration_status=regen_status,
            recharge_state=recharge_state,
            can_regenerate=can_regen,
            can_schedule_regeneration=can_sched,
            regeneration_time_remaining_secs=rem_secs,
            current_media_valve_state=media_valve_state,
            total_regenerations=_int(wt.get("total_recharges")) or _int(pval("total_regens")),
            manual_regenerations=_int(pval("manual_regens")),
            days_since_last_regeneration=days_since_last_regen,
            last_regeneration_at=last_regen_at,
            last_regeneration_event=latest_regen_event,
            avg_days_between_regenerations=avg_days_regen,
            days_in_operation=_int(wt.get("days_powered_up")) or _int(pval("days_in_operation")),
            power_outage_count=_int(pval("power_outage_count")),
            wifi_rssi_dbm=_int(wt.get("rf_signal_strength_dbm"))
            or _int(pval("rf_signal_strength_dbm")),
            aux_control_type=_int(pval("aux_control_type_enum")),
            water_shutoff_valve=valve,
            alerts=alerts,
            unread_alerts_count=effective_unread_count,
            unread_alerts=list(unread_alerts or []),
            settings=parsed_settings,
            updated_at=ref_now,
            raw_device=device,
        )
