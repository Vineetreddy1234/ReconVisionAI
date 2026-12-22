from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator


def _assume_utc(value: datetime) -> datetime:
    # SQLite drops tzinfo; every timestamp we store is UTC, so say so explicitly in API output.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


UtcDatetime = Annotated[datetime, AfterValidator(_assume_utc)]

# Pagination bounds: far beyond any real investigation, small enough that no query can overflow or explode.
MAX_OFFSET = 1_000_000
MAX_PAGE = 100_000
