"""Per-profile preferences and exact conversion at the UI boundary."""
from dataclasses import dataclass
from fractions import Fraction

from flask import g, has_request_context

import i18n


CURRENCIES = {
    "EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF", "CAD": "CA$",
    "MXN": "MX$", "AUD": "A$", "NZD": "NZ$", "BRL": "R$", "UYU": "UYU",
}
WINDOWS = (7, 14, 30, 60, 90)
PERIODS = ("7", "30", "gesamt")


@dataclass(frozen=True)
class Unit:
    code: str
    label: str
    mg: Fraction
    places: int
    price_places: int = 2

    def amount(self, mg):
        # Prefer shorter ounce values (e.g. 1 oz) if they round-trip to the same mg.
        if self.code == "oz":
            shorter = round_half_up(int(mg) * 10000 / self.mg)
            if round_half_up(shorter * self.mg / 10000) == mg:
                return decimal_text(shorter, 4, trim=True)
        parts = round_half_up(int(mg) * 10 ** self.places / self.mg)
        return decimal_text(parts, self.places, trim=True)

    def price(self, cents, mg):
        # Keep extra digits for prices per mg, which often fall below one cent.
        return round_half_up(cents * self.mg * 10 ** (self.price_places - 2) / mg)


UNITS = {
    "g": Unit("g", "Gramm", Fraction(1000), 3),
    "mg": Unit("mg", "Milligramm", Fraction(1), 0, 5),
    "oz": Unit("oz", "Unze", Fraction("28349.523125"), 5),
}


def round_half_up(value):
    return (value.numerator + value.denominator // 2) // value.denominator


def decimal_text(value, places, *, trim=False):
    if not places:
        return str(value)
    whole, remainder = divmod(int(value), 10 ** places)
    text = f"{whole},{remainder:0{places}d}"
    return i18n.number(text.rstrip("0").rstrip(",") if trim else text)


@dataclass(frozen=True)
class Preferences:
    currency: str = "EUR"
    weight_unit: str = "g"
    language: str = "de"
    coverage_days: int = 30
    stats_period: str = "30"
    revision: int = 0
    quick_mg: int | None = None
    warning_mg: int | None = None
    warning_days: int | None = None
    storage_enabled: bool = False
    budget_cents: int | None = None
    extra_quick: tuple[int, ...] = ()

    @property
    def quick_amounts(self):
        return (self.quick_mg, *self.extra_quick) if self.quick_mg else ()

    @property
    def unit(self):
        return UNITS[self.weight_unit]

    @property
    def symbol(self):
        return CURRENCIES[self.currency]

    @classmethod
    def from_form(cls, form):
        currency = form.get("currency")
        unit = form.get("weight_unit")
        language = form.get("language")
        days = form.get("coverage_days")
        period = form.get("stats_period")
        if (currency not in CURRENCIES or unit not in UNITS or language not in i18n.LANGUAGES
                or days not in {str(n) for n in WINDOWS} or period not in PERIODS):
            raise ValueError(i18n.translate("Bitte prüfe die ausgewählten Einstellungen."))
        return cls(currency, unit, language, int(days), period)


DEFAULTS = Preferences()


def current():
    return g.get("preferences", DEFAULTS) if has_request_context() else DEFAULTS


SCHEMA = """
CREATE TABLE IF NOT EXISTS preferences (
    id INTEGER PRIMARY KEY REFERENCES user_profile(id),
    currency TEXT NOT NULL,
    weight_unit TEXT NOT NULL,
    language TEXT NOT NULL,
    coverage_days INTEGER NOT NULL,
    stats_period TEXT NOT NULL,
    revision INTEGER NOT NULL,
    quick_mg INTEGER CHECK (quick_mg > 0),
    warning_mg INTEGER CHECK (warning_mg > 0),
    warning_days INTEGER CHECK (warning_days > 0),
    storage_enabled INTEGER NOT NULL DEFAULT 0 CHECK (storage_enabled IN (0, 1)),
    budget_cents INTEGER CHECK (budget_cents > 0)
);
"""

EXTRA_QUICK_SCHEMA = """
CREATE TABLE IF NOT EXISTS extra_quick (
    position INTEGER NOT NULL,
    amount_mg INTEGER NOT NULL CHECK (amount_mg > 0),
    profile_id INTEGER NOT NULL DEFAULT 1 REFERENCES user_profile(id),
    PRIMARY KEY (profile_id, position),
    UNIQUE (profile_id, amount_mg)
);
"""


def read(db):
    row = db.execute(
        "SELECT currency, weight_unit, language, coverage_days, stats_period, revision, quick_mg, "
        "warning_mg, warning_days, storage_enabled, budget_cents FROM preferences WHERE id=current_profile()"
    ).fetchone()
    if not row:
        return DEFAULTS
    extra = tuple(r[0] for r in db.execute("SELECT amount_mg FROM extra_quick WHERE profile_id=current_profile() ORDER BY position"))
    return Preferences(**dict(row), extra_quick=extra)


def save(db, form, *, quick_amounts, warning_mg, budget_cents):
    proposed = Preferences.from_form(form)
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = read(db)
        if form.get("revision") != str(old.revision):
            raise ValueError(i18n.translate("Die Einstellungen wurden geändert. Bitte lade die Seite neu."))
        if proposed.currency != old.currency and form.get("confirm_currency") != "yes":
            raise ValueError(i18n.translate("Bitte bestätige den Währungswechsel ohne Umrechnung."))
        days = form.get("warning_days", str(old.warning_days or "")).strip()
        if days and (not days.isascii() or not days.isdigit() or len(days) > 4 or int(days) < 1):
            raise ValueError(i18n.translate("Bitte gib die Reichweite in ganzen Tagen von 1 bis 9999 an."))
        storage = old.storage_enabled
        if "inventory_settings" in form or "storage_enabled" in form:
            storage = form.get("storage_enabled") == "1"
        db.execute(
            "INSERT INTO preferences(id, currency, weight_unit, language, coverage_days, stats_period, revision, "
            "quick_mg, warning_mg, warning_days, storage_enabled, budget_cents) "
            "VALUES (current_profile(), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
            "currency=excluded.currency, weight_unit=excluded.weight_unit, language=excluded.language, "
            "coverage_days=excluded.coverage_days, stats_period=excluded.stats_period, revision=excluded.revision, "
            "quick_mg=excluded.quick_mg, warning_mg=excluded.warning_mg, warning_days=excluded.warning_days, "
            "storage_enabled=excluded.storage_enabled, budget_cents=excluded.budget_cents",
            (proposed.currency, proposed.weight_unit, proposed.language,
             proposed.coverage_days, proposed.stats_period, old.revision + 1,
             quick_amounts[0] if quick_amounts else None, warning_mg, int(days) if days else None, storage, budget_cents),
        )
        db.execute("DELETE FROM extra_quick WHERE profile_id=current_profile()")
        db.executemany("INSERT INTO extra_quick(profile_id, position, amount_mg) VALUES (current_profile(), ?, ?)",
                       enumerate(quick_amounts[1:]))
