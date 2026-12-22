"""Data provenance & quality model.

Every payload returned by the API is wrapped in an ``Envelope`` that carries a
``Provenance`` block. The frontend renders it as the source/freshness badge, so
the user can always see *where* a number comes from, *when* it was collected,
*how old* it is and whether it is real-time, delayed, end-of-day or historical.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Timeliness(str, Enum):
    REALTIME = "realtime"  # streaming / exchange real-time
    DELAYED = "delayed"  # intraday, delayed by the exchange (typ. 15-20 min)
    UNSPECIFIED = "unspecified"  # intraday, but the source does not state its delay
    EOD = "eod"  # end-of-day close
    HISTORICAL = "historical"  # statistical / periodic series (macro, filings)
    REFERENCE = "reference"  # static or slowly changing reference data


class Status(str, Enum):
    OK = "ok"
    DELAYED = "delayed"
    HISTORICAL = "historical"
    STALE = "stale"  # served from cache after the upstream failed, or series not updated as expected
    PARTIAL = "partial"  # some items failed
    UNAVAILABLE = "unavailable"  # no source has this data
    ERROR = "error"  # source temporarily in error
    NOT_CONFIGURED = "not_configured"  # needs an API key


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Provenance(BaseModel):
    source: str  # human readable provider name, e.g. "Yahoo Finance"
    source_id: str  # provider id, e.g. "yahoo"
    source_url: str | None = None
    fetched_at: datetime = Field(default_factory=utcnow)
    as_of: datetime | None = None  # timestamp of the data itself (last trade, last observation)
    timeliness: Timeliness = Timeliness.DELAYED
    delay_minutes: int | None = None
    frequency: str | None = None  # D, W, M, Q, A, intraday...
    unit: str | None = None
    currency: str | None = None
    status: Status = Status.OK
    note: str | None = None  # limitations, definitions, caveats
    cached: bool = False


class Envelope(BaseModel, Generic[T]):
    data: T
    provenance: Provenance
    errors: list[str] = Field(default_factory=list)


def envelope(data: Any, prov: Provenance, errors: list[str] | None = None) -> dict:
    """Plain-dict envelope (faster than generic pydantic validation for big payloads)."""
    return {"data": data, "provenance": prov.model_dump(mode="json"), "errors": errors or []}
