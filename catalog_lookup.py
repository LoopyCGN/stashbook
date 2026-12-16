"""On-demand CannaLib display cards and the independent local CI catalogue."""

import csv
from functools import lru_cache
from http.client import HTTPException
import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import strain_provider


CI_CSV = Path(__file__).with_name("data") / "ci-strains.csv"


@lru_cache(maxsize=1)
def ci_index():
    by_id, by_name = {}, {}
    try:
        handle = CI_CSV.open(encoding="utf-8", newline="")
    except OSError:
        return by_id, by_name
    with handle:
        for row in csv.DictReader(handle):
            row["_search"] = _row_key(row)
            by_id[row["strain_id"]] = row
            by_name.setdefault(row["strain_name_display"].strip().casefold(), []).append(row)
    return by_id, by_name


def ci_type(row):
    label = (row["category_type"] or row["genetics_type"]).lower()
    if label in ("indica", "sativa"):
        return label
    if "hybrid" in label or "dominant" in label:
        return "hybrid"
    return "unknown"


def ci_name_type(name):
    rows = ci_index()[1].get(name.strip().casefold(), [])
    types = {ci_type(row) for row in rows} - {"unknown"}
    return types.pop() if len(types) == 1 else "unknown"


def percentage_range(values):
    if not isinstance(values, (tuple, list)) or len(values) != 2:
        return ""
    try:
        low, high = map(float, values)
    except (ValueError, TypeError):
        return ""
    if not 0 <= low <= high <= 100:
        return ""
    limits = list(dict.fromkeys(f"{number:.3f}".rstrip("0").rstrip(".").replace(".", ",") for number in (low, high)))
    return "–".join(limits) + " %"


def _search_key(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c))))


def _row_key(row):
    return _search_key(" ".join((row["strain_name_display"], row.get("variant", ""), row["breeder"])))


def _genetics(row):
    """Only show a complete percentage pair consistent with the catalogue label."""
    try:
        indica, sativa = (float(row[f"{kind}_percentage"]) for kind in ("indica", "sativa"))
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= indica <= 100 and 0 <= sativa <= 100 and indica + sativa == 100):
        return None
    label = (row["category_type"] or row["genetics_type"]).lower()
    if (("indica" in label and indica <= sativa) or ("sativa" in label and sativa <= indica)
            or ("balanced" in label and indica != sativa)):
        return None
    return {"indica": indica, "sativa": sativa}


def ci_card(row):
    card = {
        "name": row["strain_name_display"], "breeder": row["breeder"],
        "type": row["category_type"] or row["genetics_type"],
        "stat_type": ci_type(row), "genetics": _genetics(row),
        "local_name": row["strain_name_display"], "local_choice": "ci:" + row["strain_id"],
        "source": "CI-Strains-Pro",
    }
    for key in ("parents", "flavors", "terpenes", "variant"):
        card[key] = row.get(key, "")
    for key in ("thc", "cbd"):
        value = percentage_range([row.get(key + "_min"), row.get(key + "_max")])
        card[key] = value if value != "0 %" else ""
    return card


def ci_search(query):
    needle = _search_key(query)
    if not needle:
        return []
    tokens = needle.split()
    matches = []
    for row in ci_index()[0].values():
        key = row.get("_search") or _row_key(row)
        if not all(token in key for token in tokens):
            continue
        name = _search_key(row["strain_name_display"])
        variant = _search_key(row.get("variant", ""))
        rank = (needle not in (name, variant), not name.startswith(needle), needle not in key,
                len(name), name, ci_type(row) == "unknown", bool(variant) and variant != needle,
                not row.get("parents"), not row.get("thc_max"))
        matches.append((rank, row))
    cards = []
    seen = set()
    for _, row in sorted(matches, key=lambda match: match[0]):
        card = ci_card(row)
        key = tuple(card[k] for k in ("name", "variant", "breeder", "type", "thc", "cbd", "parents"))
        if key in seen:
            continue
        seen.add(key)
        cards.append(card)
        if len(cards) == 10:
            break
    return cards


def local_profile(name, provider_id):
    """Resolve the selected record, never guess a breeder from a shared name."""
    if provider_id:
        if provider_id.startswith("ci:"):
            row = ci_index()[0].get(provider_id[3:])
            return ci_card(row) if row else None
        if provider_id.startswith(("kushy:", "apotheke:", "apotheke-lokal:")):
            return strain_provider.profile(name, provider_id)
        return None
    matches = ci_index()[1].get(name.strip().casefold(), [])
    if len(matches) == 1:
        return ci_card(matches[0])
    if matches:
        return {"source": "CI-Strains-Pro", "name": name, "stat_type": ci_name_type(name),
                "variants": len(matches)}
    return strain_provider.profile(name, None)


def cannalib_search(query, key):
    url = "https://api.cannalib.org/v1/catalogs/strains?" + urlencode({"q": query, "limit": 10})
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "Stashbook/1"})
    if key:
        req.add_unredirected_header("X-Cannalib-Key", key)
    with urlopen(req, timeout=4) as response:
        payload = json.loads(response.read(256 * 1024))
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("Invalid catalogue response")
    cards = []
    for item in payload["items"][:10]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        name = item["name"].strip()
        if not name or len(name) > 200:
            continue
        local = ci_index()[1].get(name.casefold(), [])
        cards.append({
            "name": name, "breeder": item.get("breeder") if isinstance(item.get("breeder"), str) else "",
            "type": item.get("type") if isinstance(item.get("type"), str) else "",
            "thc": percentage_range(item.get("thc_range")), "cbd": percentage_range(item.get("cbd_range")),
            "local_name": local[0]["strain_name_display"] if local else "",
            "stat_type": ci_name_type(name),
            "local_choice": "manual",
        })
    return cards


def lookup(query, key_file):
    try:
        key = os.environ.get("CANNALIB_API_KEY", "").strip()
        if not key and key_file.is_file():
            key = key_file.read_text(encoding="utf-8").strip()
        cards = cannalib_search(query, key)
        if cards:
            return {"source": "CannaLib", "items": cards, "message": ""}
        message = "Kein Treffer bei CannaLib."
    except HTTPError as error:
        message = "CannaLib-Limit erreicht." if error.code == 429 else "CannaLib ist gerade nicht verfügbar."
        error.close()
    except (OSError, URLError, HTTPException, ValueError):
        message = "CannaLib ist gerade nicht verfügbar."
    return {"source": "CI-Strains-Pro", "items": ci_search(query), "message": message}
