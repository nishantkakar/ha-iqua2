"""Async client for iQua2, MyIqua, and Hydrolink IoT cloud APIs."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, Self
from urllib.parse import urlparse

import aiohttp

from .const import (
    API_BASE_URLS,
    DEFAULT_REFRESH_HOURS,
    DEFAULT_REQUEST_TIMEOUT,
    WEB_APP_ORIGINS,
    WEBSOCKET_URI_TTL_SECONDS,
    WS_VALVE_PROPERTY,
    ApiRegion,
)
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
    DeviceSnapshot,
    RegenerationEvent,
    decode_ws_valve_value,
    parse_iso_datetime,
)

_LOGGER = logging.getLogger(__name__)

PropertyCallback = Callable[[str, dict[str, Any]], Awaitable[None] | None]


def _decode_jwt_exp(token: str) -> float | None:
    """Extract the `exp` claim from a JWT without external dependencies."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding))
        exp = payload.get("exp")
        return float(exp) if isinstance(exp, (int, float)) else None
    except Exception:  # noqa: BLE001
        return None


def parse_ratelimit_policy(header_val: str | None) -> float | None:
    """Parse `ratelimit-policy` header (e.g. `6;w=600;burst=60`) into seconds-per-token."""
    if not header_val:
        return None
    parts = [p.strip() for p in header_val.split(";") if p.strip()]
    if not parts:
        return None
    try:
        limit = int(parts[0])
    except ValueError:
        return None
    window: int | None = None
    for part in parts[1:]:
        if part.startswith("w="):
            try:
                window = int(part.split("=", 1)[1])
            except ValueError:
                pass
    if limit > 0 and window and window > 0:
        return window / limit
    return None


class Iqua2Client:
    """Asynchronous API client for EcoWater iQua2 / MyIqua / Hydrolink devices."""

    def __init__(
        self,
        email: str,
        password: str,
        *,
        region: ApiRegion | str = ApiRegion.IQUA2,
        api_base_url: str | None = None,
        session: aiohttp.ClientSession | None = None,
        tokens: AuthTokens | None = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
    ) -> None:
        self._email = email.strip()
        self._password = password
        self._region = (
            ApiRegion(region) if region in ApiRegion._value2member_map_ else ApiRegion.IQUA2
        )
        self._api_base_url = (api_base_url or API_BASE_URLS[self._region]).rstrip("/")
        self._session = session
        self._owns_session = session is None
        self._tokens = tokens
        self._timeout = aiohttp.ClientTimeout(total=request_timeout)
        self._auth_lock = asyncio.Lock()

        # Adaptive rate-limit tracking
        self._refill_interval_seconds: float = 60.0
        self._ratelimit_remaining: int | None = None

        # Short-lived cache for `/devices/{id}/live` WebSocket URI (valid 300s server-side)
        self._ws_uri_cache: dict[str, tuple[str, float]] = {}

    @property
    def api_base_url(self) -> str:
        """Return the base REST URL in use."""
        return self._api_base_url

    @property
    def region(self) -> ApiRegion:
        """Return the configured cloud region."""
        return self._region

    @property
    def tokens(self) -> AuthTokens | None:
        """Return current authentication tokens (if logged in)."""
        return self._tokens

    @property
    def refill_interval_seconds(self) -> float:
        """Return the current adaptive token-bucket refill interval in seconds."""
        return self._refill_interval_seconds

    async def __aenter__(self) -> Self:
        await self._ensure_session()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the underlying aiohttp session if owned by this client."""
        if self._owns_session and self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
            self._owns_session = True
        return self._session

    def _base_headers(self, authenticated: bool = True) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self._region in (ApiRegion.HYDROLINK_US, ApiRegion.HYDROLINK_EU):
            origin = WEB_APP_ORIGINS[self._region]
            headers["Origin"] = origin
            headers["Referer"] = f"{origin}/"
        if authenticated and self._tokens and self._tokens.access_token:
            headers["Authorization"] = f"Bearer {self._tokens.access_token}"
        return headers

    def _set_tokens(
        self,
        access_token: str,
        refresh_token: str | None = None,
        user_id: str | None = None,
    ) -> AuthTokens:
        exp = _decode_jwt_exp(access_token)
        self._tokens = AuthTokens(
            access_token=access_token,
            refresh_token=refresh_token or (self._tokens.refresh_token if self._tokens else None),
            user_id=user_id or (self._tokens.user_id if self._tokens else None),
            expires_at=(exp - 60.0) if exp else None,
        )
        return self._tokens

    def _token_needs_refresh(self) -> bool:
        if self._tokens is None or not self._tokens.access_token:
            return True
        if self._tokens.expires_at is None:
            return False
        return time.time() >= self._tokens.expires_at

    def _update_rate_limits(self, headers: Any) -> None:
        rem = headers.get("ratelimit-remaining")
        if rem is not None:
            try:
                self._ratelimit_remaining = int(rem)
            except ValueError:
                pass
        refill = parse_ratelimit_policy(headers.get("ratelimit-policy"))
        if refill is not None:
            self._refill_interval_seconds = refill

    async def login(self, refresh_hours: int = DEFAULT_REFRESH_HOURS) -> AuthTokens:
        """Authenticate with email and password via `POST /auth/login`."""
        session = await self._ensure_session()
        url = f"{self._api_base_url}/auth/login"
        payload: dict[str, Any] = {
            "email": self._email,
            "password": self._password,
            "refresh_hours": refresh_hours,
        }
        try:
            async with session.post(
                url,
                json=payload,
                headers=self._base_headers(authenticated=False),
                timeout=self._timeout,
            ) as resp:
                self._update_rate_limits(resp.headers)
                body_text = await resp.text()
                if resp.status in (401, 403):
                    raise Iqua2AuthError("Invalid email or password")
                if resp.status == 429:
                    raise Iqua2RateLimitError(
                        "Rate limited during login",
                        retry_after=self._refill_interval_seconds,
                    )
                if resp.status != 200:
                    raise Iqua2ConnectionError(
                        f"Login failed with HTTP {resp.status}: {body_text[:200]}"
                    )
                data = json.loads(body_text)
        except aiohttp.ClientError as err:
            raise Iqua2ConnectionError(f"Network error during login: {err}") from err

        if data.get("login_code_required"):
            raise Iqua2LoginCodeRequiredError(
                login_code_token=str(data.get("login_code_token") or ""),
                login_code_expires_at=data.get("login_code_expires_at"),
            )

        access_token = data.get("access_token")
        if not access_token:
            raise Iqua2AuthError("Login succeeded without returning an access_token")

        return self._set_tokens(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            user_id=data.get("user_id"),
        )

    async def confirm_login_code(
        self,
        login_code_token: str,
        code: str,
    ) -> AuthTokens:
        """Complete two-step emailed verification via `POST /auth/login/code`."""
        session = await self._ensure_session()
        url = f"{self._api_base_url}/auth/login/code"
        payload = {
            "login_code_token": login_code_token,
            "code": code.strip(),
        }
        try:
            async with session.post(
                url,
                json=payload,
                headers=self._base_headers(authenticated=False),
                timeout=self._timeout,
            ) as resp:
                self._update_rate_limits(resp.headers)
                body_text = await resp.text()
                if resp.status in (400, 401, 403):
                    raise Iqua2AuthError("Invalid or expired verification code")
                if resp.status != 200:
                    raise Iqua2ConnectionError(
                        f"Login code confirmation failed with HTTP {resp.status}"
                    )
                data = json.loads(body_text)
        except aiohttp.ClientError as err:
            raise Iqua2ConnectionError(f"Network error confirming login code: {err}") from err

        access_token = data.get("access_token")
        if not access_token:
            raise Iqua2AuthError("Verification succeeded without returning an access_token")
        return self._set_tokens(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            user_id=data.get("user_id"),
        )

    async def refresh_tokens(self, refresh_hours: int = DEFAULT_REFRESH_HOURS) -> AuthTokens:
        """Rotate JWT tokens via `POST /auth/refresh`."""
        if not self._tokens or not self._tokens.refresh_token:
            return await self.login(refresh_hours=refresh_hours)

        session = await self._ensure_session()
        url = f"{self._api_base_url}/auth/refresh"
        payload = {
            "refresh_token": self._tokens.refresh_token,
            "refresh_hours": refresh_hours,
        }
        try:
            async with session.post(
                url,
                json=payload,
                headers=self._base_headers(authenticated=False),
                timeout=self._timeout,
            ) as resp:
                self._update_rate_limits(resp.headers)
                if resp.status != 200:
                    _LOGGER.debug(
                        "Token refresh returned HTTP %s; falling back to full login",
                        resp.status,
                    )
                    return await self.login(refresh_hours=refresh_hours)
                data = await resp.json()
        except aiohttp.ClientError as err:
            raise Iqua2ConnectionError(f"Network error refreshing token: {err}") from err

        access_token = data.get("access_token")
        if not access_token:
            return await self.login(refresh_hours=refresh_hours)
        return self._set_tokens(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
        )

    async def _ensure_authenticated(self) -> None:
        if not self._token_needs_refresh():
            return
        async with self._auth_lock:
            if not self._token_needs_refresh():
                return
            if self._tokens and self._tokens.refresh_token:
                await self.refresh_tokens()
            else:
                await self.login()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_payload: dict[str, Any] | None = None,
        retry_auth: bool = True,
    ) -> dict[str, Any]:
        """Perform an authenticated JSON request with automatic token refresh."""
        await self._ensure_authenticated()
        session = await self._ensure_session()
        url = f"{self._api_base_url}/{path.lstrip('/')}"

        try:
            async with session.request(
                method,
                url,
                json=json_payload,
                headers=self._base_headers(authenticated=True),
                timeout=self._timeout,
            ) as resp:
                self._update_rate_limits(resp.headers)

                if resp.status == 401 and retry_auth:
                    async with self._auth_lock:
                        await self.refresh_tokens()
                    return await self._request(
                        method,
                        path,
                        json_payload=json_payload,
                        retry_auth=False,
                    )

                if resp.status in (401, 403):
                    raise Iqua2AuthError(f"Unauthorized request to {path} (HTTP {resp.status})")

                if resp.status == 429:
                    reset_hdr = resp.headers.get("ratelimit-reset")
                    retry_after = self._refill_interval_seconds
                    if reset_hdr:
                        try:
                            retry_after = max(float(reset_hdr), 5.0)
                        except ValueError:
                            pass
                    raise Iqua2RateLimitError(
                        f"Rate limited on {method} {path}",
                        retry_after=retry_after,
                    )

                if resp.status == 204:
                    return {}

                body_text = await resp.text()
                if resp.status not in (200, 201):
                    raise Iqua2ConnectionError(
                        f"HTTP {resp.status} on {method} {path}: {body_text[:250]}"
                    )
                return json.loads(body_text) if body_text else {}
        except aiohttp.ClientError as err:
            raise Iqua2ConnectionError(f"Network error on {method} {path}: {err}") from err

    async def get_devices(self) -> list[dict[str, Any]]:
        """Return raw device objects associated with the user's account."""
        path = (
            "/devices?all=false&per_page=200"
            if self._region in (ApiRegion.HYDROLINK_US, ApiRegion.HYDROLINK_EU)
            else "/devices"
        )
        data = await self._request("GET", path)
        devices = data.get("data")
        return devices if isinstance(devices, list) else []

    async def get_device_detail(self, device_id: str) -> dict[str, Any]:
        """Fetch `/devices/{device_id}/detail-or-summary`."""
        data = await self._request("GET", f"/devices/{device_id}/detail-or-summary")
        device = data.get("device")
        if not isinstance(device, dict):
            raise Iqua2Error(f"Malformed device payload for {device_id}")
        return device

    async def get_device_settings(self, device_id: str) -> dict[str, Any]:
        """Fetch configurable settings via `GET /devices/{device_id}/settings`."""
        return await self._request("GET", f"/devices/{device_id}/settings")

    async def set_device_setting(
        self,
        device_id: str,
        setting_name: str,
        value: Any,
    ) -> dict[str, Any]:
        """Update a device setting via `PATCH /devices/{device_id}/settings`."""
        try:
            return await self._request(
                "PATCH",
                f"/devices/{device_id}/settings",
                json_payload={"settings": {setting_name: value}},
            )
        except Iqua2ConnectionError as err:
            raise Iqua2CommandError(f"Failed updating setting {setting_name}: {err}") from err

    async def get_latest_regeneration_event(self, device_id: str) -> RegenerationEvent | None:
        """Fetch the most recent regeneration event via `GET /devices/{id}/regeneration-events`."""
        data = await self._request("GET", f"/devices/{device_id}/regeneration-events?page=1&per_page=1")
        items = data.get("data")
        if not isinstance(items, list) or not items:
            return None
        first = items[0]
        if not isinstance(first, dict):
            return None
        return RegenerationEvent(
            event_id=str(first.get("id") or ""),
            start_time=parse_iso_datetime(first.get("start_time")),
            end_time=parse_iso_datetime(first.get("end_time")),
        )

    async def get_device_alerts(
        self,
        device_id: str,
        *,
        status: str = "unread",
        per_page: int = 10,
    ) -> tuple[int, list[CloudAlertItem]]:
        """Fetch cloud alerts for a device via `GET /devices/{id}/alerts`."""
        data = await self._request(
            "GET",
            f"/devices/{device_id}/alerts?status={status}&page=1&per_page={per_page}",
        )
        total = int(data.get("total") or 0)
        raw_alerts = data.get("alerts") or []
        parsed: list[CloudAlertItem] = []
        for item in raw_alerts:
            if not isinstance(item, dict):
                continue
            parsed.append(
                CloudAlertItem(
                    alert_id=str(item.get("id") or ""),
                    alert_type=str(item.get("type") or ""),
                    title=str(item.get("title") or ""),
                    message=str(item.get("message") or ""),
                    level=str(item.get("level") or "info"),
                    timestamp=parse_iso_datetime(item.get("timestamp")),
                    is_read=bool(item.get("is_read", False)),
                )
            )
        return total, parsed

    async def mark_all_alerts_as_read(self, device_id: str) -> dict[str, Any]:
        """Dismiss/mark all cloud alerts read via `PUT /devices/{id}/alerts/mark-all-as-read`."""
        try:
            return await self._request("PUT", f"/devices/{device_id}/alerts/mark-all-as-read")
        except Iqua2ConnectionError as err:
            raise Iqua2CommandError(
                f"Failed marking alerts as read on device {device_id}: {err}"
            ) from err

    async def get_device_snapshot(
        self,
        device_id: str,
        *,
        include_settings: bool = False,
        include_extended: bool = False,
        realtime_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> DeviceSnapshot:
        """Fetch and normalize full telemetry, valve state, alerts, and optional settings/events."""
        device = await self.get_device_detail(device_id)
        settings = await self.get_device_settings(device_id) if include_settings else None
        latest_regen: RegenerationEvent | None = None
        unread_total: int | None = None
        unread_items: list[CloudAlertItem] | None = None

        if include_extended:
            try:
                latest_regen = await self.get_latest_regeneration_event(device_id)
            except Iqua2Error as err:
                _LOGGER.debug("Non-fatal error fetching regeneration events: %s", err)
            try:
                unread_total, unread_items = await self.get_device_alerts(
                    device_id, status="unread", per_page=5
                )
            except Iqua2Error as err:
                _LOGGER.debug("Non-fatal error fetching unread alerts: %s", err)

        return DeviceSnapshot.from_api(
            device,
            settings_payload=settings,
            realtime_overrides=realtime_overrides,
            latest_regen_event=latest_regen,
            unread_alerts_total=unread_total,
            unread_alerts=unread_items,
        )

    async def send_command(
        self,
        device_id: str,
        function: str,
        action: str,
    ) -> dict[str, Any]:
        """Send an action command via `PUT /devices/{device_id}/command`."""
        try:
            return await self._request(
                "PUT",
                f"/devices/{device_id}/command",
                json_payload={"function": function, "action": action},
            )
        except Iqua2ConnectionError as err:
            raise Iqua2CommandError(
                f"Command {function}/{action} failed on device {device_id}: {err}"
            ) from err

    async def open_water_shutoff_valve(self, device_id: str) -> dict[str, Any]:
        """Open the whole-house water shutoff valve (enable house water flow)."""
        return await self.send_command(device_id, "water_shutoff_valve", "open")

    async def close_water_shutoff_valve(self, device_id: str) -> dict[str, Any]:
        """Close the whole-house water shutoff valve (shut off house water flow)."""
        return await self.send_command(device_id, "water_shutoff_valve", "close")

    async def start_regeneration(self, device_id: str) -> dict[str, Any]:
        """Trigger an immediate softener regeneration/recharge cycle."""
        return await self.send_command(device_id, "regenerate", "regenerate")

    async def schedule_regeneration(self, device_id: str) -> dict[str, Any]:
        """Schedule a softener regeneration for the next configured recharge time."""
        return await self.send_command(device_id, "regenerate", "schedule")

    async def cancel_scheduled_regeneration(self, device_id: str) -> dict[str, Any]:
        """Cancel a previously scheduled regeneration cycle."""
        return await self.send_command(device_id, "regenerate", "cancel")

    def _resolve_ws_url(self, ws_uri: str) -> str:
        if ws_uri.startswith(("wss://", "ws://")):
            return ws_uri
        parsed = urlparse(self._api_base_url)
        ws_scheme = "wss" if parsed.scheme == "https" else "ws"
        path = ws_uri if ws_uri.startswith("/") else f"/{ws_uri}"
        return f"{ws_scheme}://{parsed.netloc}{path}"

    async def get_live_websocket_url(
        self,
        device_id: str,
        *,
        force_refresh: bool = False,
    ) -> str:
        """Obtain a signed WebSocket URL from `GET /devices/{device_id}/live`.

        Caches the URI for 240 seconds (server validity is 300 seconds) to preserve
        the strict `/live` token bucket (6 requests per 600 seconds on iQua2).
        """
        now = time.monotonic()
        cached = self._ws_uri_cache.get(device_id)
        if not force_refresh and cached and (now - cached[1]) < WEBSOCKET_URI_TTL_SECONDS:
            return cached[0]

        data = await self._request("GET", f"/devices/{device_id}/live")
        ws_uri = data.get("websocket_uri")
        if not ws_uri:
            raise Iqua2Error(f"No websocket_uri returned for device {device_id}")
        full_url = self._resolve_ws_url(str(ws_uri))
        self._ws_uri_cache[device_id] = (full_url, now)
        return full_url

    async def stream_live_updates(
        self,
        device_id: str,
        on_property: PropertyCallback,
        *,
        duration_seconds: float | None = 300.0,
        stop_event: asyncio.Event | None = None,
    ) -> None:
        """Open a real-time WebSocket stream and invoke `on_property(name, payload)`.

        Opening this socket sets `app_active=True` on the softener so `current_water_flow_gpm`
        and `water_shutoff_valve` stream in real time. Automatically filters spurious firmware
        counter spikes on `water_shutoff_valve`.
        """
        session = await self._ensure_session()
        ws_url = await self.get_live_websocket_url(device_id)
        started_at = time.monotonic()

        try:
            async with session.ws_connect(ws_url, heartbeat=25.0) as ws:
                while True:
                    if stop_event and stop_event.is_set():
                        break
                    if duration_seconds is not None:
                        remaining = duration_seconds - (time.monotonic() - started_at)
                        if remaining <= 0:
                            break
                        recv_timeout = min(15.0, remaining)
                    else:
                        recv_timeout = 15.0

                    try:
                        msg = await asyncio.wait_for(ws.receive(), timeout=recv_timeout)
                    except TimeoutError:
                        continue

                    if msg.type == aiohttp.WSMsgType.TEXT:
                        try:
                            payload = json.loads(msg.data)
                        except json.JSONDecodeError:
                            continue

                        frames = payload if isinstance(payload, list) else [payload]
                        for frame in frames:
                            if not isinstance(frame, dict):
                                continue
                            if frame.get("type") != "property" or "name" not in frame:
                                continue
                            prop_name = str(frame["name"])
                            if (
                                prop_name == WS_VALVE_PROPERTY
                                and decode_ws_valve_value(frame.get("value")) is None
                            ):
                                _LOGGER.debug(
                                    "Ignoring spurious WS valve counter frame: %r",
                                    frame.get("value"),
                                )
                                continue

                            res = on_property(prop_name, frame)
                            if asyncio.iscoroutine(res):
                                await res

                            if prop_name == "app_active" and frame.get("value") in (
                                False,
                                0,
                                "false",
                                "False",
                            ):
                                return
                    elif msg.type in (
                        aiohttp.WSMsgType.CLOSED,
                        aiohttp.WSMsgType.CLOSING,
                        aiohttp.WSMsgType.ERROR,
                    ):
                        self._ws_uri_cache.pop(device_id, None)
                        break
        except aiohttp.ClientResponseError as err:
            self._ws_uri_cache.pop(device_id, None)
            raise Iqua2ConnectionError(f"WebSocket handshake failed: {err}") from err
        except aiohttp.ClientError as err:
            raise Iqua2ConnectionError(f"WebSocket error: {err}") from err

    async def run_continuous_live_stream(
        self,
        device_id: str,
        on_property: PropertyCallback,
        *,
        stop_event: asyncio.Event,
    ) -> None:
        """Maintain an Always-On 24/7 WebSocket connection with rate-limit-aware backoff."""
        backoff = self._refill_interval_seconds
        max_backoff = 1800.0
        session_max_seconds = 3300.0 if self._region == ApiRegion.IQUA2 else 175.0

        while not stop_event.is_set():
            try:
                await self.stream_live_updates(
                    device_id,
                    on_property,
                    duration_seconds=session_max_seconds,
                    stop_event=stop_event,
                )
                backoff = self._refill_interval_seconds
                if not stop_event.is_set():
                    # Brief pause before opening next session window
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=2.0)
                    except TimeoutError:
                        pass
            except Iqua2RateLimitError as rl_err:
                wait_s = max(rl_err.retry_after, backoff)
                _LOGGER.debug("24/7 WS stream rate-limited; backing off %.1fs", wait_s)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=wait_s)
                except TimeoutError:
                    pass
                backoff = min(wait_s * 2, max_backoff)
            except Iqua2Error as err:
                _LOGGER.debug("24/7 WS stream error (%s); retrying in %.1fs", err, backoff)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                except TimeoutError:
                    pass
                backoff = min(backoff * 2, max_backoff)
