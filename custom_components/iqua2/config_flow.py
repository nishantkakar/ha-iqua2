"""Config flow, Reconfigure flow, and Options flow for iQua2 Water Softener & Shutoff Valve."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ._lib import (
    ApiRegion,
    AuthTokens,
    Iqua2AuthError,
    Iqua2Client,
    Iqua2ConnectionError,
    Iqua2Error,
    Iqua2LoginCodeRequiredError,
    Iqua2RateLimitError,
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
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    REGION_LABELS,
)

_LOGGER = logging.getLogger(__name__)

CONF_VERIFICATION_CODE = "verification_code"


class Iqua2ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config, reauth, and reconfigure flows for iQua2."""

    VERSION = 1

    def __init__(self) -> None:
        self._pending_email: str = ""
        self._pending_password: str = ""
        self._pending_region: str = ApiRegion.IQUA2.value
        self._pending_always_on_ws: bool = DEFAULT_ALWAYS_ON_WEBSOCKET
        self._login_code_token: str = ""
        self._target_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> Iqua2OptionsFlow:
        """Return the options flow handler."""
        return Iqua2OptionsFlow()

    async def _async_finalize_login(
        self,
        client: Iqua2Client,
        tokens: AuthTokens,
    ) -> ConfigFlowResult:
        """Verify devices exist and create or update the config entry."""
        devices = await client.get_devices()
        if not devices:
            return self.async_abort(reason="no_devices")

        unique_key = f"{self._pending_region}:{(tokens.user_id or self._pending_email).lower()}"
        entry_data = {
            CONF_EMAIL: self._pending_email,
            CONF_PASSWORD: self._pending_password,
            CONF_REGION: self._pending_region,
            CONF_ALWAYS_ON_WEBSOCKET: self._pending_always_on_ws,
            CONF_ACCESS_TOKEN: tokens.access_token,
            CONF_REFRESH_TOKEN: tokens.refresh_token,
            CONF_USER_ID: tokens.user_id,
        }

        if self._target_entry is not None:
            return self.async_update_reload_and_abort(
                self._target_entry,
                data_updates=entry_data,
            )

        await self.async_set_unique_id(unique_key)
        self._abort_if_unique_id_configured()

        first = devices[0]
        props = first.get("properties") or {}
        model_name = (
            ((first.get("enriched_data") or {}).get("water_treatment") or {}).get("model")
            or (props.get("model_description") or {}).get("value")
            or self._pending_email
        )
        title = str(model_name) if len(devices) == 1 else f"iQua2 ({self._pending_email})"

        return self.async_create_entry(
            title=title,
            data=entry_data,
            options={
                CONF_SCAN_INTERVAL_MINUTES: DEFAULT_SCAN_INTERVAL_MINUTES,
                CONF_LIVE_STREAM_SECONDS: DEFAULT_LIVE_STREAM_SECONDS,
                CONF_ALWAYS_ON_WEBSOCKET: self._pending_always_on_ws,
            },
        )

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle initial email/password/region sign-in step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._pending_email = user_input[CONF_EMAIL].strip()
            self._pending_password = user_input[CONF_PASSWORD]
            self._pending_region = user_input.get(CONF_REGION, ApiRegion.IQUA2.value)
            self._pending_always_on_ws = bool(
                user_input.get(CONF_ALWAYS_ON_WEBSOCKET, DEFAULT_ALWAYS_ON_WEBSOCKET)
            )

            client = Iqua2Client(
                email=self._pending_email,
                password=self._pending_password,
                region=self._pending_region,
                session=async_get_clientsession(self.hass),
            )
            try:
                tokens = await client.login()
                return await self._async_finalize_login(client, tokens)
            except Iqua2LoginCodeRequiredError as code_req:
                self._login_code_token = code_req.login_code_token
                return await self.async_step_login_code()
            except Iqua2AuthError:
                errors["base"] = "invalid_auth"
            except Iqua2RateLimitError:
                errors["base"] = "rate_limited"
            except (Iqua2ConnectionError, Iqua2Error):
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during iQua2 setup")
                errors["base"] = "unknown"

        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL, default=self._pending_email): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_REGION, default=self._pending_region): vol.In(REGION_LABELS),
                vol.Optional(
                    CONF_ALWAYS_ON_WEBSOCKET, default=self._pending_always_on_ws
                ): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Allow users to update email, password, or cloud platform via ⋮ -> Reconfigure."""
        self._target_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            self._pending_email = user_input[CONF_EMAIL].strip()
            self._pending_password = user_input[CONF_PASSWORD]
            self._pending_region = user_input.get(CONF_REGION, ApiRegion.IQUA2.value)
            self._pending_always_on_ws = bool(
                self._target_entry.options.get(
                    CONF_ALWAYS_ON_WEBSOCKET,
                    self._target_entry.data.get(
                        CONF_ALWAYS_ON_WEBSOCKET, DEFAULT_ALWAYS_ON_WEBSOCKET
                    ),
                )
            )
            client = Iqua2Client(
                email=self._pending_email,
                password=self._pending_password,
                region=self._pending_region,
                session=async_get_clientsession(self.hass),
            )
            try:
                tokens = await client.login()
                return await self._async_finalize_login(client, tokens)
            except Iqua2LoginCodeRequiredError as code_req:
                self._login_code_token = code_req.login_code_token
                return await self.async_step_login_code()
            except Iqua2AuthError:
                errors["base"] = "invalid_auth"
            except Iqua2RateLimitError:
                errors["base"] = "rate_limited"
            except (Iqua2ConnectionError, Iqua2Error):
                errors["base"] = "cannot_connect"

        cur_email = str(self._target_entry.data.get(CONF_EMAIL, ""))
        cur_region = str(self._target_entry.data.get(CONF_REGION, ApiRegion.IQUA2.value))
        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL, default=cur_email): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_REGION, default=cur_region): vol.In(REGION_LABELS),
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    async def async_step_login_code(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle two-step emailed verification code if required by the account."""
        errors: dict[str, str] = {}

        if user_input is not None:
            client = Iqua2Client(
                email=self._pending_email,
                password=self._pending_password,
                region=self._pending_region,
                session=async_get_clientsession(self.hass),
            )
            try:
                tokens = await client.confirm_login_code(
                    self._login_code_token,
                    user_input[CONF_VERIFICATION_CODE],
                )
                return await self._async_finalize_login(client, tokens)
            except Iqua2AuthError:
                errors["base"] = "invalid_verification_code"
            except (Iqua2ConnectionError, Iqua2Error):
                errors["base"] = "cannot_connect"

        schema = vol.Schema({vol.Required(CONF_VERIFICATION_CODE): str})
        return self.async_show_form(
            step_id="login_code",
            data_schema=schema,
            description_placeholders={"email": self._pending_email},
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> ConfigFlowResult:
        """Trigger re-authentication when password or token becomes invalid."""
        self._target_entry = self._get_reauth_entry()
        self._pending_email = str(entry_data.get(CONF_EMAIL, ""))
        self._pending_region = str(entry_data.get(CONF_REGION, ApiRegion.IQUA2.value))
        self._pending_always_on_ws = bool(
            entry_data.get(CONF_ALWAYS_ON_WEBSOCKET, DEFAULT_ALWAYS_ON_WEBSOCKET)
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Confirm updated credentials during re-authentication."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._pending_password = user_input[CONF_PASSWORD]
            client = Iqua2Client(
                email=self._pending_email,
                password=self._pending_password,
                region=self._pending_region,
                session=async_get_clientsession(self.hass),
            )
            try:
                tokens = await client.login()
                return await self._async_finalize_login(client, tokens)
            except Iqua2LoginCodeRequiredError as code_req:
                self._login_code_token = code_req.login_code_token
                return await self.async_step_login_code()
            except Iqua2AuthError:
                errors["base"] = "invalid_auth"
            except (Iqua2ConnectionError, Iqua2Error):
                errors["base"] = "cannot_connect"

        schema = vol.Schema({vol.Required(CONF_PASSWORD): str})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            description_placeholders={"email": self._pending_email},
            errors=errors,
        )


class Iqua2OptionsFlow(OptionsFlow):
    """Handle configurable polling, on-demand stream duration, and 24/7 WebSocket mode."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage iQua2 options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        cur_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL_MINUTES,
            DEFAULT_SCAN_INTERVAL_MINUTES,
        )
        cur_live = self.config_entry.options.get(
            CONF_LIVE_STREAM_SECONDS,
            DEFAULT_LIVE_STREAM_SECONDS,
        )
        cur_always_on = bool(
            self.config_entry.options.get(
                CONF_ALWAYS_ON_WEBSOCKET,
                self.config_entry.data.get(
                    CONF_ALWAYS_ON_WEBSOCKET,
                    DEFAULT_ALWAYS_ON_WEBSOCKET,
                ),
            )
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL_MINUTES, default=cur_interval): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES),
                ),
                vol.Required(CONF_ALWAYS_ON_WEBSOCKET, default=cur_always_on): bool,
                vol.Required(CONF_LIVE_STREAM_SECONDS, default=cur_live): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=30, max=1800),
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
