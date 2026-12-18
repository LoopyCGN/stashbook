"""Calendar reports and purchase breakdowns for the statistics dashboard."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction

from preferences import round_half_up
import preferences


STRAIN_TYPES = {"indica": "Indica", "sativa": "Sativa", "hybrid": "Hybrid", "unknown": "Unbekannt"}


@dataclass
class Summary:
    spending: int = 0
    purchased_mg: int = 0
    consumption_mg: int = 0
    strains: set = field(default_factory=set)
    days: set = field(default_factory=set)


def _month(text, fallback, current):
    try:
        month = date.fromisoformat(text + "-01")
    except ValueError:
        return fallback
    return month if month <= current and month.isoformat()[:7] == text else fallback


def review(purchases, deductions, today, args):
    current = today.replace(day=1)
    second = _month(args.get("monat_b", ""), current, current)
    prior = (second - timedelta(days=1)).replace(day=1) if second > date.min else second
    first = _month(args.get("monat_a", ""), prior, current)
    year = args.get("jahr", today.year, type=int)
    if not 1 <= year <= today.year:
        year = today.year

    months = {date(year, n, 1): Summary() for n in range(1, (today.month if year == today.year else 12) + 1)}
    annual = Summary()
    selected = {first: Summary(), second: Summary()}

    def targets(day):
        if day > today:
            return
        month = day.replace(day=1)
        if month in selected:
            yield selected[month]
        if day.year == year:
            yield annual
            yield months[month]

    for row in purchases:
        for summary in targets(date.fromisoformat(row["purchased_on"])):
            summary.spending += row["price_cents"]
            summary.purchased_mg += row["amount_mg"]
            summary.strains.add(row["strain_name"])
    for row in deductions:
        if row["reason"] != "consumption":
            continue
        day = date.fromisoformat(row["deducted_on"])
        for summary in targets(day):
            summary.consumption_mg += row["amount_mg"]
            summary.days.add(day)
            summary.strains.add(row["strain_name"])
    return dict(year=year, annual=annual, months=months, first=first, second=second,
                a=selected[first], b=selected[second])


def budget(purchases, today, limit):
    if limit is None:
        return None
    start, end = today.replace(day=1).isoformat(), today.isoformat()
    spent = sum(row["price_cents"] for row in purchases if start <= row["purchased_on"] <= end)
    return dict(limit=limit, spent=spent, remaining=limit - spent)


def _average(scores):
    if scores:
        # All stored scores are exact half stars. Round the mean once to tenths.
        return round_half_up(Fraction(int(sum(scores.values()) * 10), len(scores)))


def origins(purchases):
    shops = {}
    for row in purchases:
        name = row["shop"].strip()
        shop = shops.setdefault(name.casefold(), dict(name=name, spent=0, strains={}, batches={}))
        shop["spent"] += row["price_cents"]
        # A shared batch contributes once to each shop where it was bought.
        if row["batch_stars"] is not None:
            shop["batches"][row["batch_id"]] = row["batch_stars"]
        if row["strain_stars"] is not None:
            shop["strains"][row["strain_id"]] = row["strain_stars"]
    for shop in shops.values():
        shop["strain_average"] = _average(shop["strains"])
        shop["batch_average"] = _average(shop["batches"])
    return sorted(shops.values(), key=lambda shop: (-shop["spent"], shop["name"].casefold()))


def price_history(purchases, unit):
    histories = defaultdict(list)
    for row in sorted(purchases, key=lambda p: (p["purchased_on"], p["booked_at"] or "", p["id"])):
        histories[row["strain_name"]].append(dict(
            day=row["purchased_on"], shop=row["shop"], id=row["id"],
            price=unit.price(row["price_cents"], row["amount_mg"]),
        ))
    results = []
    for name in sorted(histories, key=str.casefold):
        points = histories[name]
        high = max(p["price"] for p in points)
        results.append(dict(name=name, points=points, high=high,
                            delta=points[-1]["price"] - points[0]["price"] if len(points) > 1 else None))
    return results


def stock_age(purchases, today):
    lots = []
    for row in purchases:
        age = (today - date.fromisoformat(row["purchased_on"])).days
        if row["remaining_mg"] > 0 and age >= 0:
            lots.append(dict(name=row["strain_name"], code=row["batch_code"], day=row["purchased_on"],
                             age=age, remaining_mg=row["remaining_mg"], id=row["id"]))
    return sorted(lots, key=lambda lot: (-lot["age"], lot["id"]))


def daily_average(amount, days):
    return (amount + days // 2) // days if days else None


def rounded_cents(amount):
    return daily_average(amount.numerator, amount.denominator)


def low_stock(remaining_mg):
    return 0 < remaining_mg <= (preferences.current().warning_mg or 0)


def inventory_coverage(today, purchases, deductions, stock):
    end = today.isoformat()
    dates = [row["purchased_on"] for row in purchases]
    daily = defaultdict(int)
    for row in deductions:
        dates.append(row["deducted_on"])
        if row["reason"] == "consumption":
            daily[date.fromisoformat(row["deducted_on"])] += row["amount_mg"]
    first = min((day for day in dates if day <= end), default=None)
    result = coverage(today, date.fromisoformat(first) if first else None, daily, stock)
    result["daily_mg"] = daily
    threshold = preferences.current().warning_days
    days = result["coverage"]
    result["low_coverage"] = threshold is not None and days is not None and days <= threshold
    return result


def coverage(today, first_booking, daily, stock):
    window = preferences.current().coverage_days
    start = max(today - timedelta(days=window - 1), first_booking) if first_booking else today
    days = (today - start).days + 1 if first_booking else 0
    consumed = sum(amount for day, amount in daily.items() if start <= day <= today)
    return {
        "days": days, "consumed": consumed, "average": daily_average(consumed, days),
        "coverage": stock * days // consumed if consumed else None,
    }


def stocktakes(db):
    return db.execute(
        "SELECT t.*, p.strain_id, s.name AS strain_name, b.code AS batch_code, "
        "t.counted_mg - t.previous_mg AS amount_mg "
        "FROM stocktake t JOIN active_purchase p ON p.id=t.purchase_id JOIN strain s ON s.id=p.strain_id "
        "LEFT JOIN strain_batch b ON b.id=p.batch_id"
    )
