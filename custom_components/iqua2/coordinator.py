"""DataUpdateCoordinator for iQua2 Water Softener & Shutoff Valve."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ._lib import (
    ApiRegion,
    AuthTokens,
    CloudAlertItem,
    DeviceSnapshot,
    Iqua2AuthError,
    Iqua2Client,
    Iqua2CommandError,
    Iqua2ConnectionError,
    Iqua2Error,
    Iqua2RateLimitError,
    RegenerationEvent,
    ValveStatus,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ALWAYS_ON_WEBSOCKET,
    CONF_LIVE_STREAM_SECONDS,
    CONF_REFRESH_TOKEN,
    CONF_REGION,
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_USER_ID,
    DEFAULT_ALWAYS_ON_WEBSOCKET,
    DEFAULT_LIVE_STREAM_SECONDS,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    SETTINGS_REFRESH_EVERY_N_POLLS,
)

_LOGGER = logging.getLogger(__name__)

type Iqua2ConfigEntry = ConfigEntry[Iqua2DataUpdateCoordinator]


class Iqua2DataUpdateCoordinator(DataUpdateCoordinator[dict[str, DeviceSnapshot]]):
    """Manage polling, commands, and on-demand or 24/7 WebSocket streaming for iQua2 devices."""

    config_entry: Iqua2ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: Iqua2ConfigEntry) -> None:
        scan_minutes = int(
            entry.options.get(
                CONF_SCAN_INTERVAL_MINUTES,
                entry.data.get(CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES),
            )
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=scan_minutes),
        )

        stored_access = entry.data.get(CONF_ACCESS_TOKEN)
        stored_refresh = entry.data.get(CONF_REFRESH_TOKEN)
        initial_tokens = (
            AuthTokens(
                access_token=stored_access,
                refresh_token=stored_refresh,
                user_id=entry.data.get(CONF_USER_ID),
            )
            if stored_access
            else None
        )

        self.client = Iqua2Client(
            email=entry.data[CONF_EMAIL],
            password=entry.data[CONF_PASSWORD],
            region=entry.data.get(CONF_REGION, ApiRegion.IQUA2.value),
            session=async_get_clientsession(hass),
            tokens=initial_tokens,
        )

        self._device_ids: list[str] = []
        self._poll_counter: int = 0
        self._cached_settings: dict[str, dict[str, Any]] = {}
        self._cached_regen_events: dict[str, RegenerationEvent | None] = {}
        self._cached_unread_alerts: dict[str, tuple[int, list[CloudAlertItem]]] = {}
        self._realtime_props: dict[str, dict[str, dict[str, Any]]] = {}
        self._live_tasks: dict[str, asyncio.Task[None]] = {}
        self._live_stop_events: dict[str, asyncio.Event] = {}
        self._followup_tasks: set[asyncio.Task[None]] = set()
        self.pending_valve_targets: dict[str, ValveStatus] = {}

    @property
    def always_on_websocket(self) -> bool:
        """Return True if Always-On 24/7 WebSocket streaming is enabled."""
        return bool(
            self.config_entry.options.get(
                CONF_ALWAYS_ON_WEBSOCKET,
                self.config_entry.data.get(
                    CONF_ALWAYS_ON_WEBSOCKET,
                    DEFAULT_ALWAYS_ON_WEBSOCKET,
                ),
            )
        )

    @property
    def live_stream_duration(self) -> float:
        """Return configured duration (seconds) for on-demand live WebSocket sessions."""
        return float(
            self.config_entry.options.get(
                CONF_LIVE_STREAM_SECONDS,
                DEFAULT_LIVE_STREAM_SECONDS,
            )
        )

    def _persist_tokens_if_changed(self) -> None:
        tokens = self.client.tokens
        if not tokens or not tokens.access_token:
            return
        if (
            tokens.access_token != self.config_entry.data.get(CONF_ACCESS_TOKEN)
            or tokens.refresh_token != self.config_entry.data.get(CONF_REFRESH_TOKEN)
        ):
            new_data = {
                **self.config_entry.data,
                CONF_ACCESS_TOKEN: tokens.access_token,
                CONF_REFRESH_TOKEN: tokens.refresh_token,
                CONF_USER_ID: tokens.user_id,
            }
            self.hass.config_entries.async_update_entry(self.config_entry, data=new_data)

    def _rebuild_snapshot_from_cache(
        self,
        device_id: str,
        raw_device: dict[str, Any],
    ) -> DeviceSnapshot:
        unread_pair = self._cached_unread_alerts.get(device_id)
        return DeviceSnapshot.from_api(
            raw_device,
            settings_payload=self._cached_settings.get(device_id),
            realtime_overrides=self._realtime_props.get(device_id),
            latest_regen_event=self._cached_regen_events.get(device_id),
            unread_alerts_total=unread_pair[0] if unread_pair else None,
            unread_alerts=unread_pair[1] if unread_pair else None,
        )

    async def _async_update_data(self) -> dict[str, DeviceSnapshot]:
        """Fetch latest telemetry, settings, regeneration history, and alerts."""
        try:
            if not self._device_ids:
                raw_devices = await self.client.get_devices()
                self._device_ids = [str(d["id"]) for d in raw_devices if d.get("id")]
                if not self._device_ids:
                    raise UpdateFailed("No iQua2 devices found on this account")

            refresh_extended = (self._poll_counter % SETTINGS_REFRESH_EVERY_N_POLLS) == 0
            self._poll_counter += 1

            snapshots: dict[str, DeviceSnapshot] = {}
            for dev_id in self._device_ids:
                raw_detail = await self.client.get_device_detail(dev_id)

                if refresh_extended or dev_id not in self._cached_settings:
                    try:
                        self._cached_settings[dev_id] = await self.client.get_device_settings(
                            dev_id
                        )
                    except Iqua2Error as err:
                        _LOGGER.debug("Non-fatal error fetching settings for %s: %s", dev_id, err)

                if refresh_extended or dev_id not in self._cached_regen_events:
                    try:
                        self._cached_regen_events[dev_id] = (
                            await self.client.get_latest_regeneration_event(dev_id)
                        )
                    except Iqua2Error as err:
                        _LOGGER.debug(
                            "Non-fatal error fetching regeneration events for %s: %s",
                            dev_id,
                            err,
                        )

                if refresh_extended or dev_id not in self._cached_unread_alerts:
                    try:
                        self._cached_unread_alerts[dev_id] = await self.client.get_device_alerts(
                            dev_id, status="unread", per_page=5
                        )
                    except Iqua2Error as err:
                        _LOGGER.debug("Non-fatal error fetching alerts for %s: %s", dev_id, err)

                snap = self._rebuild_snapshot_from_cache(dev_id, raw_detail)

                target = self.pending_valve_targets.get(dev_id)
                if target is not None and (
                    snap.water_shutoff_valve.status == target
                    or snap.water_shutoff_valve.has_error
                ):
                    self.pending_valve_targets.pop(dev_id, None)

                snapshots[dev_id] = snap

            self._persist_tokens_if_changed()
            return snapshots

        except Iqua2AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except Iqua2RateLimitError as err:
            if self.data:
                _LOGGER.warning(
                    "iQua2 cloud rate limit reached (retry in %.0fs); keeping cached telemetry",
                    err.retry_after,
                )
                return self.data
            raise UpdateFailed(f"Rate limited by iQua2 cloud: {err}") from err
        except (Iqua2ConnectionError, Iqua2Error) as err:
            raise UpdateFailed(f"Error communicating with iQua2 cloud: {err}") from err

    async def async_ensure_configured_streams(self) -> None:
        """Start 24/7 WebSocket streams automatically if `always_on_websocket` is enabled."""
        if not self.always_on_websocket or not self.data:
            return
        for dev_id in self.data:
            await self.async_start_live_stream(dev_id, continuous=True)

    def is_live_stream_active(self, device_id: str) -> bool:
        """Return True if a live WebSocket stream is currently open for `device_id`."""
        task = self._live_tasks.get(device_id)
        return task is not None and not task.done()

    async def async_start_live_stream(
        self,
        device_id: str,
        *,
        duration_seconds: float | None = None,
        continuous: bool = False,
    ) -> None:
        """Start an on-demand or continuous 24/7 live WebSocket stream."""
        if self.is_live_stream_active(device_id):
            return

        stop_event = asyncio.Event()
        self._live_stop_events[device_id] = stop_event
        duration = duration_seconds if duration_seconds is not None else self.live_stream_duration

        async def _on_prop(prop_name: str, frame: dict[str, Any]) -> None:
            dev_rt = self._realtime_props.setdefault(device_id, {})
            dev_rt[prop_name] = frame
            if not self.data or device_id not in self.data:
                return
            current = self.data[device_id]
            updated = self._rebuild_snapshot_from_cache(device_id, current.raw_device)
            target = self.pending_valve_targets.get(device_id)
            if target is not None and updated.water_shutoff_valve.status == target:
                self.pending_valve_targets.pop(device_id, None)
            self.async_set_updated_data({**self.data, device_id: updated})

        async def _runner() -> None:
            try:
                if continuous:
                    await self.client.run_continuous_live_stream(
                        device_id,
                        _on_prop,
                        stop_event=stop_event,
                    )
                else:
                    await self.client.stream_live_updates(
                        device_id,
                        _on_prop,
                        duration_seconds=duration,
                        stop_event=stop_event,
                    )
            except Iqua2Error as err:
                _LOGGER.debug("Live WebSocket stream ended for %s: %s", device_id, err)
            finally:
                self._live_tasks.pop(device_id, None)
                self._live_stop_events.pop(device_id, None)
                if self.data:
                    self.async_update_listeners()

        task = self.config_entry.async_create_background_task(
            self.hass,
            _runner(),
            name=f"iqua2_live_ws_{device_id}",
        )
        self._live_tasks[device_id] = task
        self.async_update_listeners()

    async def async_stop_live_stream(self, device_id: str) -> None:
        """Stop an active live WebSocket stream for `device_id`."""
        ev = self._live_stop_events.get(device_id)
        if ev:
            ev.set()
        task = self._live_tasks.pop(device_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._live_stop_events.pop(device_id, None)
        self.async_update_listeners()

    def _schedule_post_command_polls(self, delays: tuple[float, ...] = (8.0, 20.0)) -> None:
        """Schedule follow-up refreshes after physical valve/regeneration actuation."""

        async def _delayed_refresh(delay: float) -> None:
            await asyncio.sleep(delay)
            await self.async_request_refresh()

        for delay in delays:
            task = self.config_entry.async_create_background_task(
                self.hass,
                _delayed_refresh(delay),
                name=f"iqua2_followup_{delay}s",
            )
            self._followup_tasks.add(task)
            task.add_done_callback(self._followup_tasks.discard)

    async def async_set_valve(self, device_id: str, *, open_valve: bool) -> None:
        """Open or close the whole-house water shutoff valve with live transition tracking."""
        target = ValveStatus.OPEN if open_valve else ValveStatus.CLOSED
        self.pending_valve_targets[device_id] = target
        self.async_update_listeners()

        try:
            if open_valve:
                await self.client.open_water_shutoff_valve(device_id)
            else:
                await self.client.close_water_shutoff_valve(device_id)
        except Iqua2CommandError as err:
            self.pending_valve_targets.pop(device_id, None)
            self.async_update_listeners()
            raise HomeAssistantError(str(err)) from err

        if device_id in self._realtime_props:
            self._realtime_props[device_id].pop("water_shutoff_valve", None)

        await self.async_start_live_stream(device_id, duration_seconds=60.0)
        self._schedule_post_command_polls((8.0, 20.0))

    async def async_dismiss_alerts(self, device_id: str) -> None:
        """Mark all cloud alerts as read for `device_id`."""
        try:
            await self.client.mark_all_alerts_as_read(device_id)
        except Iqua2CommandError as err:
            raise HomeAssistantError(str(err)) from err

        self._cached_unread_alerts[device_id] = (0, [])
        await self.async_request_refresh()

    async def async_set_setting(self, device_id: str, setting_name: str, value: Any) -> None:
        """Update a configurable device setting and refresh cached settings."""
        try:
            updated_settings = await self.client.set_device_setting(device_id, setting_name, value)
        except Iqua2CommandError as err:
            raise HomeAssistantError(str(err)) from err

        if isinstance(updated_settings, dict) and "settings" in updated_settings:
            self._cached_settings[device_id] = updated_settings
        else:
            self._cached_settings.pop(device_id, None)
        await self.async_request_refresh()

    async def async_shutdown_streams(self) -> None:
        """Cancel any active WebSocket streams and follow-up tasks during unload."""
        for dev_id in list(self._live_tasks):
            await self.async_stop_live_stream(dev_id)
        for task in list(self._followup_tasks):
            task.cancel()
        self._followup_tasks.clear()
