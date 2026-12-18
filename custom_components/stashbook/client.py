"""Read a single profile's status without requesting any strain names."""

import asyncio
import re
from dataclasses import dataclass

from aiohttp import ClientError, ClientSession
from yarl import URL

DOMAIN = "stashbook"


class InvalidKey(Exception):
    """The server rejected the credential."""


class Unavailable(Exception):
    """The server could not be reached."""


class InvalidResponse(Exception):
    """The server does not provide a valid Stashbook status."""


def server_url(value: str) -> str:
    """Accept an HTTP(S) base URL, optionally with a reverse proxy path."""
    url = URL(value.strip())
    if (
        url.scheme not in ("https", "http")
        or not url.host
        or url.user is not None
        or url.password is not None
        or not url.port
        or url.query_string
        or url.fragment
    ):
        raise ValueError
    return str(url).rstrip("/")


@dataclass(frozen=True)
class Status:
    profile: str
    total_mg: int
    coverage_days: int | None
    low_stock_count: int
    low_stock: bool
    low_coverage: bool

    @classmethod
    def parse(cls, profile: str, data: object) -> "Status":
        if not re.fullmatch("[0-9a-f]{32}", profile) or not isinstance(data, dict):
            raise InvalidResponse
        for field in ("total_mg", "low_stock_count", "coverage_days"):
            if field == "coverage_days" and field in data and data[field] is None:
                continue
            if type(data.get(field)) is not int or data[field] < 0:
                raise InvalidResponse
        if (
            data.get("low_stock") is not (data["low_stock_count"] > 0)
            or type(data.get("low_coverage")) is not bool
        ):
            raise InvalidResponse
        return cls(
            profile,
            data["total_mg"],
            data["coverage_days"],
            data["low_stock_count"],
            data["low_stock"],
            data["low_coverage"],
        )


async def read_status(session: ClientSession, url: str, key: str) -> Status:
    if not re.fullmatch(r"sb_[A-Za-z0-9_-]{43}", key):
        raise InvalidKey
    try:
        async with (
            asyncio.timeout(10),
            session.get(
                url + "/api/v1/status",
                headers={"Authorization": f"Bearer {key}"},
                allow_redirects=False,
            ) as response,
        ):
            if response.status in (401, 403):
                raise InvalidKey
            if response.status >= 500 or response.status == 429:
                raise Unavailable
            if response.status != 200 or response.content_type != "application/json":
                raise InvalidResponse
            return Status.parse(
                response.headers.get("X-Stashbook-Profile", ""), await response.json()
            )
    except (TimeoutError, ClientError):
        raise Unavailable from None
    except ValueError:
        raise InvalidResponse from None
