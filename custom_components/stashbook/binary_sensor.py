"""Alert states for automations."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)

from . import StashbookEntity

ALERTS = tuple(
    BinarySensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_registry_enabled_default=False,
    )
    for key in ("low_stock", "low_coverage", "empty")
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(StashbookAlert(entry, description) for description in ALERTS)


class StashbookAlert(StashbookEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        if self.entity_description.key == "empty":
            return data.total_mg == 0
        return getattr(data, self.entity_description.key)
