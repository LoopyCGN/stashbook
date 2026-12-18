"""Connect one Stashbook profile and replace its key without changing entities."""

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_API_KEY, CONF_NAME, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import (
    DOMAIN,
    InvalidKey,
    InvalidResponse,
    Unavailable,
    read_status,
    server_url,
)


class StashbookConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._connect("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._connect("reauth_confirm", user_input, self._get_reauth_entry())

    async def async_step_reconfigure(self, user_input=None):
        return await self._connect("reconfigure", user_input, self._get_reconfigure_entry())

    async def _connect(self, step, user_input, entry=None):
        errors = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            try:
                url = server_url(
                    user_input[CONF_URL] if step != "reauth_confirm" else entry.data[CONF_URL]
                )
                status = await read_status(async_get_clientsession(self.hass), url, key)
            except ValueError:
                errors["base"] = "invalid_url"
            except InvalidKey:
                errors["base"] = "invalid_auth"
            except Unavailable:
                errors["base"] = "cannot_connect"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            else:
                data = {CONF_URL: url, CONF_API_KEY: key}
                if entry is not None:
                    if status.profile != entry.unique_id:
                        return self.async_abort(reason="wrong_profile")
                    return self.async_update_reload_and_abort(entry, data=data)
                await self.async_set_unique_id(status.profile)
                self._abort_if_unique_id_configured()
                title = user_input[CONF_NAME].strip() or "Stashbook"
                return self.async_create_entry(title=title, data=data)

        fields = {}
        if step == "user":
            fields[vol.Required(CONF_NAME, default="Stashbook")] = str
        if step != "reauth_confirm":
            fields[vol.Required(CONF_URL)] = str
        fields[vol.Required(CONF_API_KEY)] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
        # Never suggest an existing secret, especially when the destination changes.
        values = user_input or (entry.data if entry else {})
        schema = self.add_suggested_values_to_schema(
            vol.Schema(fields), {k: values[k] for k in (CONF_URL, CONF_NAME) if k in values}
        )
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors)
