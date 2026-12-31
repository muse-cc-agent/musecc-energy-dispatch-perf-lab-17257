"""Paging for decision listings.

The HTTP layer lists recent decisions in bounded pages. Parsing is
strict about integers and clamps page size so a client cannot ask
the service to serialize an unbounded history in one response.
"""

from dataclasses import dataclass

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 500


@dataclass
class Page:
    """One page request: zero based offset plus bounded limit."""

    offset: int = 0
    limit: int = DEFAULT_PAGE_SIZE

    def envelope(self, rows):
        """Return the page slice plus paging metadata."""
        total = len(rows)
        sliced = rows[self.offset:self.offset + self.limit]
        return {"rows": sliced, "total": total, "offset": self.offset,
                "limit": self.limit,
                "next_offset": (self.offset + self.limit
                                if self.offset + self.limit < total
                                else None)}


def _first(query, name):
    values = (query or {}).get(name)
    if isinstance(values, list):
        return values[0] if values else None
    return values


def parse_page(query):
    """Build a Page from parsed query string values."""
    raw_offset = _first(query, "offset")
    raw_limit = _first(query, "limit")
    try:
        offset = int(raw_offset) if raw_offset is not None else 0
        limit = int(raw_limit) if raw_limit is not None else DEFAULT_PAGE_SIZE
    except (TypeError, ValueError):
        raise ValueError("offset and limit must be integers")
    if offset < 0:
        raise ValueError("offset must be non negative")
    if limit <= 0:
        raise ValueError("limit must be positive")
    return Page(offset=offset, limit=min(limit, MAX_PAGE_SIZE))


def page_count(total, limit):
    """Return how many pages a row total spans at a page size."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    return (int(total) + limit - 1) // limit if total else 0


def has_next(page, total):
    """Return True when another page follows this one."""
    return page.offset + page.limit < int(total)


def clamp_page(page, total):
    """Return a page whose offset stays inside the row total."""
    if total <= 0:
        return Page(offset=0, limit=page.limit)
    last_offset = ((int(total) - 1) // page.limit) * page.limit
    return Page(offset=min(page.offset, last_offset), limit=page.limit)
