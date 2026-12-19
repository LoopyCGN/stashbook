"""Inventory measurements for one Stashbook profile."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfMass, UnitOfTime

from . import StashbookEntity

SENSORS = (
    SensorEntityDescription(
        key="total_mg",
        translation_key="stock",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        suggested_display_precision=3,
    ),
    SensorEntityDescription(
        key="coverage_days",
        translation_key="coverage",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
    ),
    SensorEntityDescription(
        key="low_stock_count",
        translation_key="low_stock_count",
        icon="mdi:counter",
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(StashbookSensor(entry, description) for description in SENSORS)


class StashbookSensor(StashbookEntity, SensorEntity):
    @property
    def native_value(self) -> int | float | None:
        data = self.coordinator.data
        if self.entity_description.key == "total_mg":
            return data.total_mg / 1000
        return getattr(data, self.entity_description.key)
