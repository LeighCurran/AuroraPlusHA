import json
import logging
from typing import Any

import requests
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import aurora_init
from .const import (
    CONF_SERVICE_AGREEMENT_ID,
    CONF_TOKEN,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

# PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
AUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_TOKEN): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class AuroraPlusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """AuroraPlus config flow."""

    VERSION = 0
    MINOR_VERSION = 1
    reauth_entry = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._configure(user_input)

    async def _configure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """
        Get token from the user, and create a new service.

        If self.reauth_entry is set, this entry will be updated instead.

        """
        errors = {}
        if user_input is not None:
            try:
                token = json.loads(user_input.get(CONF_TOKEN))
            except json.JSONDecodeError:
                token = None

            if not isinstance(token, dict):
                errors = {
                    "base": "json",
                }
                return await self._show_auth_form(errors)

            try:
                api = await self.hass.async_add_executor_job(aurora_init, token)
            except ConfigEntryAuthFailed, ValueError:
                errors = {
                    "base": "auth",
                }
                return await self._show_auth_form(errors)
            except requests.exceptions.HTTPError:
                errors = {
                    "base": "http",
                }
                return await self._show_auth_form(errors)
            except OSError, ConfigEntryNotReady:
                errors = {
                    "base": "system",
                }
                return await self._show_auth_form(errors)

            try:
                address = api.premiseAddress
                await self.async_set_unique_id(api.serviceAgreementID)

                if self.reauth_entry:
                    self._abort_if_unique_id_mismatch()
                    return self.async_update_reload_and_abort(
                        self.reauth_entry,
                        data_updates={
                            CONF_TOKEN: token,
                        },
                        reason="reauth_successful",
                    )

                else:
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=address,
                        data={
                            CONF_SERVICE_AGREEMENT_ID: api.serviceAgreementID,
                            CONF_TOKEN: token,
                        },
                    )
            except ConfigEntryAuthFailed:
                errors = {
                    "base": "auth",
                }
                return await self._show_auth_form(errors)

        return await self._show_auth_form(errors)

    async def _show_auth_form(
        self, errors: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="user",
            data_schema=AUTH_SCHEMA,
            errors=errors or {},
            description_placeholders={
                "token_page": "https://shtrom.github.io/AuroraPlus/",  # nosec
                "token_instructions": "https://github.com/LeighCurran/AuroraPlus/tree/main?tab=readme-ov-file#obtain-a-token",  # nosec
            },
        )

    async def async_step_reauth(self, user_input=None) -> ConfigFlowResult:
        """Perform reauth upon an API authentication error."""
        self.reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        """Dialog that informs the user that reauth is required."""
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm",
                data_schema=vol.Schema({}),
            )

        return await self.async_step_user()
