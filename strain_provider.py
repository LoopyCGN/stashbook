"""Search the small, bundled product and cultivar catalogues offline.

The catalogue index is refreshed on file replacement without a restart.
"""

import csv
from functools import lru_cache
import re
import unicodedata
from pathlib import Path

import settings


class ProviderError(Exception):
    """The local catalogue could not be read or contained invalid data."""


DATA_DIR = Path(__file__).with_name("data")
KUSHY_CSV = DATA_DIR / "kushy.csv"
APOTHEKE_CSV = DATA_DIR / "apothekenprodukte.csv"
MAX_RESULTS = 15


def _normalise(value: str) -> str:
    """Make names comparable without caring about accents or punctuation."""
    decomposed = unicodedata.normalize("NFKD", value)
    without_accents = "".join(
        character for character in decomposed
        if not unicodedata.combining(character)
    )
    return " ".join(re.findall(r"[\w]+", without_accents.casefold(), re.UNICODE))


def _read_catalogue(
    path: Path,
    *,
    provider_prefix: str,
    source: str,
    aliases_required: bool,
) -> list[dict[str, str | list[str]]]:
    """Read and validate one catalogue, converting its rows to search records."""
    path = Path(path)
    required = {"id", "name"}
    if aliases_required:
        required.add("aliases")

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames
            if not fields or len(fields) != len(set(fields)) or not required.issubset(fields):
                raise ProviderError

            records: list[dict[str, str | list[str]]] = []
            for row in reader:
                # Empty lines are harmless; a partially populated row is not,
                # since silently dropping it would hide catalogue data loss.
                if not row or all(value in (None, "") for value in row.values()):
                    continue
                if None in row or any(row.get(field) is None for field in required):
                    raise ProviderError

                identifier = row["id"].strip()
                name = row["name"].strip()
                if not identifier or not name:
                    raise ProviderError
                if provider_prefix == "kushy" and not re.fullmatch(r"[0-9]+", identifier):
                    raise ProviderError

                aliases_text = row.get("aliases") or ""
                aliases = [alias.strip() for alias in aliases_text.split("|") if alias.strip()]
                details = {key: row[key].strip() for key in ("variant", "breeder", "flavors")
                           if (row.get(key) or "").strip()}
                kind = (row.get("strain_type") or "").strip().lower()
                if kind in {"indica", "sativa", "hybrid"}:
                    details["stat_type"] = kind
                records.append({
                    **details,
                    "name": name,
                    "provider_id": f"{provider_prefix}:{identifier}",
                    "source": source,
                    "_names": [_normalise(value) for value in (name, *aliases, details.get("variant", ""),
                                                               details.get("breeder", "")) if value],
                })
            return records
    except ProviderError:
        raise
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        raise ProviderError from exc


def _match_rank(query: str, names: list[str]) -> tuple[int, int] | None:
    if any(name == query for name in names):
        return (0, 0)
    prefix_lengths = [len(name) for name in names if name.startswith(query)]
    if prefix_lengths:
        return (1, min(prefix_lengths))
    substring_lengths = [len(name) for name in names if query in name]
    if substring_lengths:
        return (2, min(substring_lengths))

    query_tokens = query.split()
    token_matches = []
    for name in names:
        name_tokens = name.split()
        if all(token in name_tokens for token in query_tokens):
            token_matches.append(len(name_tokens))
    if token_matches:
        return (3, min(token_matches))
    return None


def _index():
    paths = [KUSHY_CSV, APOTHEKE_CSV]
    local_path = settings.setting("PHARMACY_CSV")
    if local_path is not None:
        if not local_path.strip():
            raise ProviderError
        paths.append(Path(local_path))
    try:
        return _build_index(tuple((p, p.stat().st_mtime_ns) for p in paths))
    except OSError as exc:
        raise ProviderError from exc


@lru_cache(maxsize=1)
def _build_index(files):
    sources = (("kushy", "Kushy"), ("apotheke", "DE-Apothekenprodukt"),
               ("apotheke-lokal", "Eigene Apothekenliste"))
    by_id, by_name = {}, {}
    for (path, _), (prefix, source) in zip(files, sources):
        records = _read_catalogue(path, provider_prefix=prefix, source=source, aliases_required=prefix != "kushy")
        for record in records:
            if record["provider_id"] in by_id:
                raise ProviderError
            by_id[record["provider_id"]] = record
            by_name.setdefault(record["name"].casefold(), []).append(record)
    return by_id, by_name


def profile(name, provider_id):
    try:
        by_id, by_name = _index()
    except ProviderError:
        return None
    if provider_id:
        record = by_id.get(provider_id)
    else:
        matches = by_name.get(name.strip().casefold(), [])
        if len(matches) > 1:
            types = {row["stat_type"] for row in matches if row.get("stat_type")}
            return {"name": name, "source": "Katalog", "variants": len(matches),
                    "stat_type": types.pop() if len(types) == 1 else "unknown"}
        record = matches[0] if matches else None
    return {k: v for k, v in record.items() if not k.startswith("_")} if record else None


def search(query: str) -> list[dict[str, str]]:
    """Return up to 15 deterministic local catalogue matches for ``query``."""
    if not isinstance(query, str):
        return []
    normalized_query = _normalise(query)
    if not normalized_query:
        return []
    records = _index()[0].values()
    ranked: list[tuple[tuple[int, int], int, dict[str, str | list[str]]]] = []
    for position, record in enumerate(records):
        rank = _match_rank(normalized_query, record["_names"])  # type: ignore[arg-type]
        if rank is not None:
            ranked.append((rank, position, record))

    # Keep file order for ties: it is stable, predictable, and lets catalogue
    # maintainers choose the order of equally good matches.
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [
        {key: value for key, value in record.items() if isinstance(value, str)}
        for _, _, record in ranked[:MAX_RESULTS]
    ]
