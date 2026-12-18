"""Local, read-only Stashbook integration."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .client import (
    DOMAIN,
    InvalidKey,
    InvalidResponse,
    Status,
    Unavailable,
    read_status,
)

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)
StashbookEntry = ConfigEntry[DataUpdateCoordinator[Status]]


async def async_setup_entry(hass: HomeAssistant, entry: StashbookEntry) -> bool:
    """Use one request per minute for all entities of the profile."""
    session = async_get_clientsession(hass)

    async def update() -> Status:
        try:
            status = await read_status(session, entry.data[CONF_URL], entry.data[CONF_API_KEY])
        except InvalidKey:
            raise ConfigEntryAuthFailed("Stashbook rejected the API key") from None
        except (Unavailable, InvalidResponse):
            raise UpdateFailed("Cannot read Stashbook status") from None
        if status.profile != entry.unique_id:
            raise ConfigEntryAuthFailed("Unexpected Stashbook profile")
        return status

    coordinator = DataUpdateCoordinator(
        hass,
        logging.getLogger(__name__),
        name=DOMAIN,
        config_entry=entry,
        update_interval=timedelta(minutes=1),
        update_method=update,
        always_update=False,
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StashbookEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


class StashbookEntity(CoordinatorEntity[DataUpdateCoordinator[Status]]):
    _attr_has_entity_name = True

    def __init__(self, entry: StashbookEntry, description) -> None:
        super().__init__(entry.runtime_data)
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            name=entry.title,
            identifiers={(DOMAIN, entry.unique_id)},
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
        )
