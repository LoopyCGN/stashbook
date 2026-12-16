"""Statistics dashboard, time ranges and chart preparation."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from fractions import Fraction

from flask import g, render_template, request, url_for

import i18n
from i18n import translate as tr
import reports
from reports import STRAIN_TYPES, daily_average


STATS_TABS = {"uebersicht": "Übersicht", "konsum": "Konsum", "sorten": "Sorten", "finanzen": "Finanzen",
              "rueckblick": "Rückblick"}


def _stat_date(value, fallback):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return fallback


def _month_end(day):
    return day.replace(day=monthrange(day.year, day.month)[1])


def _consumption_chart(start, end, daily, first_booking, interval, page):
    first_of_month = end.replace(day=1)
    if interval == "tag":
        bucket_count = (end - start).days + 1
    elif interval == "woche":
        bucket_count = ((end - start).days + start.weekday()) // 7 + 1
    else:
        bucket_count = (end.year - start.year) * 12 + end.month - start.month + 1
    page_count = (bucket_count + 29) // 30
    page = max(1, min(page, page_count))
    days = []
    for offset in range((page - 1) * 30, min(page * 30, bucket_count)):
        if interval == "tag":
            left = right = end - timedelta(days=offset)
            label = i18n.display_date(left, "short")
        elif interval == "woche":
            monday = end - timedelta(days=end.weekday() + offset * 7)
            left, right = max(start, monday), min(end, monday + timedelta(days=6))
            label = i18n.display_date(left, "short")
        else:
            year, month = divmod(first_of_month.year * 12 + first_of_month.month - 1 - offset, 12)
            month_start = date(year, month + 1, 1)
            left, right = max(start, month_start), min(end, _month_end(month_start))
            label = i18n.display_date(month_start, "month")
        amounts = [daily.get(left + timedelta(days=i), 0) for i in range((right - left).days + 1)]
        amount = sum(amounts)
        recorded_days = max(0, (right - max(first_booking, left)).days + 1) if first_booking else 0
        free_days = recorded_days - sum(value > 0 for value in amounts)
        rolling = None
        if interval == "tag" and first_booking and left >= first_booking:
            samples = min(7, (left - first_booking).days + 1)
            rolling = daily_average(sum(daily.get(left - timedelta(days=i), 0) for i in range(samples)), samples)
        days.append({
            "label": label, "amount_mg": amount, "rolling": rolling, "recorded": bool(recorded_days),
            "tracked_days": recorded_days, "free_days": free_days,
            "date_label": i18n.display_date(left) if left == right else f"{i18n.display_date(left)} – {i18n.display_date(right)}",
        })
    days.reverse()
    maximum = max((max(day["amount_mg"], day["rolling"] or 0) for day in days), default=0)
    for day in days:
        day["height"] = day["amount_mg"] * 100 / maximum if maximum else 0
        day["line"] = day["rolling"] * 100 / maximum if day["rolling"] is not None and maximum else None
    return days, page, page_count, maximum


def render(db, today):
    tab = request.args.get("ansicht", "uebersicht")
    if tab not in STATS_TABS:
        tab = "uebersicht"
    period = request.args.get("zeitraum", g.preferences.stats_period)
    if period not in ("7", "30", "gesamt", "frei"):
        period = g.preferences.stats_period
    default_start = today - timedelta(days=29)

    purchases = db.execute(
        "SELECT p.*, s.name AS strain_name, b.remaining_mg, batch.code AS batch_code, "
        "sr.stars AS strain_stars, br.stars AS batch_stars FROM active_purchase p "
        "JOIN strain s ON s.id=p.strain_id JOIN purchase_balance b ON b.id=p.id "
        "LEFT JOIN strain_batch batch ON batch.id=p.batch_id "
        "LEFT JOIN rating sr ON sr.strain_id=p.strain_id LEFT JOIN rating br ON br.batch_id=p.batch_id"
    ).fetchall()
    deductions = db.execute(
        "SELECT d.*, p.strain_id, s.name AS strain_name, s.strain_type "
        "FROM active_deduction d JOIN purchase p ON p.id=d.purchase_id JOIN strain s ON s.id=p.strain_id"
    ).fetchall()
    purchase_by_id = {row["id"]: row for row in purchases}
    first_dates = [row["purchased_on"] for row in purchases] + [row["deducted_on"] for row in deductions]
    first_record = min((day for day in first_dates if day <= today.isoformat()), default=None)
    first_booking = date.fromisoformat(first_record) if first_record else None

    start, end = default_start, today
    if period == "7":
        start = today - timedelta(days=6)
    elif period == "gesamt":
        start = first_booking or today
    elif period == "frei":
        start = min(_stat_date(request.args.get("von"), default_start), today)
        end = min(_stat_date(request.args.get("bis"), today), today)
        start, end = sorted((start, end))
    tracked_start = max(start, first_booking) if first_booking else None
    tracked_days = max(0, (end - tracked_start).days + 1) if tracked_start else 0
    event_kind = request.args.get("buchung", "alle")
    if event_kind not in ("alle", "purchase", "consumption", "loss", "stocktake"):
        event_kind = "alle"

    daily = defaultdict(int)
    by_strain, by_type = defaultdict(int), defaultdict(int)
    monthly = defaultdict(lambda: {"spending": 0, "consumption": Fraction(0), "loss": Fraction(0)})
    cost = {"consumption": Fraction(0), "loss": Fraction(0)}
    events = []
    purchased_mg = spending_cents = loss_mg = 0

    period_purchases = []
    for row in purchases:
        day = date.fromisoformat(row["purchased_on"])
        if not start <= day <= end:
            continue
        period_purchases.append(row)
        purchased_mg += row["amount_mg"]
        spending_cents += row["price_cents"]
        monthly[day.strftime("%Y-%m")]["spending"] += row["price_cents"]
        events.append((day, 0, row["id"], {
            "date": day.isoformat(), "kind": "purchase", "strain_name": row["strain_name"],
            "amount_mg": row["amount_mg"], "price_cents": row["price_cents"], "shop": row["shop"],
            **({"booked_at": row["booked_at"]} if row["booked_at"] else {}),
        }))

    for row in deductions:
        day = date.fromisoformat(row["deducted_on"])
        amount = row["amount_mg"]
        reason = row["reason"]
        if reason == "consumption":
            daily[day] += amount
        if not start <= day <= end:
            continue
        purchase = purchase_by_id[row["purchase_id"]]
        booked_cost = Fraction(amount * purchase["price_cents"], purchase["amount_mg"])
        cost[reason] += booked_cost
        monthly[day.strftime("%Y-%m")][reason] += booked_cost
        if reason == "consumption":
            by_strain[row["strain_id"], row["strain_name"]] += amount
            by_type[tr(STRAIN_TYPES.get(row["strain_type"], STRAIN_TYPES["unknown"]))] += amount
        else:
            loss_mg += amount
        events.append((day, 1 if reason == "consumption" else 2, row["id"], {
            "date": day.isoformat(), "kind": reason, "strain_name": row["strain_name"],
            "amount_mg": amount, "price_cents": None, "shop": "",
            **({"booked_at": row["booked_at"]} if row["booked_at"] else {}),
        }))

    for row in reports.stocktakes(db):
        day = date.fromisoformat(row["checked_on"])
        if start <= day <= end:
            events.append((day, 3, row["id"], dict(row, date=row["checked_on"], kind="stocktake")))

    # Preserve the original ordering for entries without a time.
    events.sort(key=lambda event: (event[1], event[2]))
    events.sort(key=lambda event: (event[0], event[3].get("booked_at") or ""), reverse=True)

    def ranked(items):
        return sorted(items, key=lambda row: (-row["amount_mg"], row["name"].casefold(), row["name"]))

    strain_consumption = ranked([
        {"name": name, "amount_mg": amount} for (_, name), amount in by_strain.items()
    ])
    type_consumption = [
        {"label": row["name"], "amount_mg": row["amount_mg"]}
        for row in ranked([{"name": name, "amount_mg": amount} for name, amount in by_type.items()])
    ]
    consumption_mg = sum(by_strain.values())
    period_daily = {day: amount for day, amount in daily.items() if start <= day <= end}
    consumption_days = len(period_daily)

    stock = 0
    stock_value = Fraction(0)
    for row in purchases:
        rest = row["remaining_mg"]
        stock += rest
        stock_value += Fraction(rest * row["price_cents"], row["amount_mg"])
    coverage = reports.coverage(today, first_booking, daily, stock)
    span = (end - start).days + 1
    comparison = None
    if period != "gesamt" and first_booking and (start - first_booking).days >= span:
        previous_start = start - timedelta(days=span)
        previous = sum(amount for day, amount in daily.items() if previous_start <= day < start)
        comparison = {"delta": consumption_mg - previous, "previous": previous}

    interval = request.args.get("einheit")
    if interval not in ("tag", "woche", "monat"):
        if period == "gesamt" or span > 180:
            interval = "monat"
        else:
            interval = "tag" if span <= 31 else "woche"
    chart, chart_page, chart_pages, chart_max = _consumption_chart(
        start, end, daily, first_booking, interval, request.args.get("seite", 1, type=int)
    )

    month = _stat_date(request.args.get("monat", "") + "-01", end.replace(day=1))
    month = max(start.replace(day=1), min(month.replace(day=1), end.replace(day=1)))
    month_end = _month_end(month)
    calendar_days = [None] * month.weekday()
    for number in range(1, month_end.day + 1):
        day = month.replace(day=number)
        if not start <= day <= end:
            calendar_days.append(None)
            continue
        amount = daily.get(day, 0)
        calendar_days.append({"date": day, "amount": amount, "recorded": first_booking and day >= first_booking})
    calendar_max = max((day["amount"] for day in calendar_days if day), default=0)

    weekdays = []
    for i, label in enumerate(i18n.DAYS[i18n.language()]):
        amount = sum(value for day, value in period_daily.items() if day.weekday() == i)
        matching_days = (tracked_days + 6 - (i - tracked_start.weekday()) % 7) // 7 if tracked_days else 0
        weekdays.append({"name": label, "amount_mg": daily_average(amount, matching_days)})

    query = {"zeitraum": period}
    if period == "frei":
        query.update(von=start.isoformat(), bis=end.isoformat())

    def stats_url(**changes):
        return url_for("statistics", **{**query, "ansicht": tab, **changes})

    free_days = tracked_days - consumption_days
    return render_template(
        "statistics.html", tab=tab, tabs={key: tr(label) for key, label in STATS_TABS.items()}, period=period, start=start, end=end, today=today,
        review=reports.review(purchases, deductions, today, request.args) if tab == "rueckblick" else None,
        budget=reports.budget(purchases, today, g.preferences.budget_cents),
        origins=reports.origins(period_purchases) if tab == "finanzen" else [],
        prices=reports.price_history(period_purchases, g.preferences.unit) if tab == "sorten" else [],
        stock_age=reports.stock_age(purchases, today) if tab == "sorten" else [],
        daily_spending=daily_average(spending_cents, span), span=span,
        free_days=free_days, free_share=daily_average(free_days * 1000, tracked_days),
        stats_url=stats_url, comparison=comparison, tracked_days=tracked_days, coverage=coverage, stock=stock,
        consumption_mg=consumption_mg, loss_mg=loss_mg, spending_cents=spending_cents,
        consumption_days=consumption_days, average_mg=daily_average(consumption_mg, tracked_days),
        per_consumption_day=daily_average(consumption_mg, consumption_days),
        chart=chart, interval=interval, chart_page=chart_page, chart_pages=chart_pages, chart_max=chart_max,
        month=month, calendar=calendar_days, calendar_max=calendar_max, weekday_labels=i18n.DAYS[i18n.language()],
        previous_month=(month - timedelta(days=1)).strftime("%Y-%m") if month > start.replace(day=1) else None,
        next_month=(month_end + timedelta(days=1)).strftime("%Y-%m") if month_end < end else None,
        weekdays=weekdays, event_kind=event_kind, strain_consumption=strain_consumption, type_consumption=type_consumption,
        events=[row for _, _, _, row in events
                if event_kind in ("alle", row["kind"])],
        consumption_cost=reports.rounded_cents(cost["consumption"]), loss_cost=reports.rounded_cents(cost["loss"]),
        stock_value=reports.rounded_cents(stock_value),
        average_price=g.preferences.unit.price(spending_cents, purchased_mg) if purchased_mg else None,
        monthly_costs=[(key, values["spending"], reports.rounded_cents(values["consumption"]), reports.rounded_cents(values["loss"]))
                       for key, values in sorted(monthly.items(), reverse=True)],
    )
