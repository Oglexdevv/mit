"""Core parsing and aggregation for task 4.

This module is deliberately separate from the HTTP server: the service, the
HTML page and the tests all use the same functions, and the aggregation rules
stay in one place. It is a self-contained copy of the logic from task 3 so the
task 4 folder can run without the other folders.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

MS_PER_MINUTE = 60_000
MIN_PLAY_MS = 30_000
DEFAULT_TOP = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class Play:
    """One history record, reduced to the fields the summary needs."""

    played_at: datetime
    ms_played: int
    track: str | None
    artist: str | None

    @property
    def is_music(self) -> bool:
        """Return True for a music track and False for a podcast."""
        return self.track is not None


def parse_timestamp(value: object, record_number: int) -> datetime:
    """Parse one ``ts`` value or raise a ``ValueError`` naming the record."""
    if not isinstance(value, str):
        raise ValueError(
            f"record {record_number}: ts must be a string, "
            f"got {type(value).__name__}"
        )
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError as exc:
        raise ValueError(
            f"record {record_number}: invalid ts {value!r}; "
            f"expected YYYY-MM-DDTHH:MM:SSZ"
        ) from exc


def is_non_empty_string(value: object) -> bool:
    """Return True for a string containing at least one non-space character."""
    return isinstance(value, str) and bool(value.strip())


def parse_record(record: object, record_number: int) -> Play:
    """Validate one record and return a :class:`Play`.

    Music records need a non-empty track and artist. Podcast records have
    ``null`` for both. Anything else is malformed and rejected.
    """
    if not isinstance(record, dict):
        raise ValueError(
            f"record {record_number}: expected a JSON object, "
            f"got {type(record).__name__}"
        )

    timestamp = parse_timestamp(record.get("ts"), record_number)

    ms_played = record.get("ms_played")
    if isinstance(ms_played, bool) or not isinstance(ms_played, int):
        raise ValueError(
            f"record {record_number}: ms_played must be a whole number, "
            f"got {ms_played!r}"
        )
    if ms_played < 0:
        raise ValueError(
            f"record {record_number}: ms_played cannot be negative, "
            f"got {ms_played}"
        )

    track = record.get("master_metadata_track_name")
    artist = record.get("master_metadata_album_artist_name")

    if track is None and artist is None:
        return Play(timestamp, ms_played, None, None)

    if is_non_empty_string(track) and is_non_empty_string(artist):
        return Play(timestamp, ms_played, track, artist)

    raise ValueError(
        f"record {record_number}: track and artist must both be non-empty "
        f"strings, or both null for a podcast"
    )


def parse_history(records: object) -> list[Play]:
    """Validate a decoded history and return its plays.

    ``records`` is already-decoded JSON. The top level must be a list; every
    element is validated so a bad upload is rejected before it is stored.
    """
    if not isinstance(records, list):
        raise ValueError(
            f"history must be a JSON list of records, "
            f"got {type(records).__name__}"
        )
    return [
        parse_record(record, record_number)
        for record_number, record in enumerate(records, start=1)
    ]


def build_year_summary(
    plays: list[Play], year: int, top: int = DEFAULT_TOP
) -> dict[str, object]:
    """Build the same JSON structure as task 3 for one year.

    Milliseconds are summed before any rounding. The displayed minutes are
    floor divisions by 60,000. Ranking uses the raw millisecond totals, with
    names as deterministic tie-breakers.
    """
    if top < 0:
        raise ValueError("top cannot be negative")

    total_ms = 0
    artist_ms: dict[str, int] = {}
    track_plays: dict[tuple[str, str], int] = {}
    month_ms = [0] * 12

    for play in plays:
        if not (
            play.played_at.year == year
            and play.is_music
            and play.ms_played >= MIN_PLAY_MS
        ):
            continue

        # is_music guarantees both names are set.
        assert play.track is not None and play.artist is not None
        total_ms += play.ms_played

        artist_ms[play.artist] = artist_ms.get(play.artist, 0) + play.ms_played

        track_key = (play.track, play.artist)
        track_plays[track_key] = track_plays.get(track_key, 0) + 1

        month_ms[play.played_at.month - 1] += play.ms_played

    artist_rows = sorted(
        artist_ms.items(), key=lambda item: (-item[1], item[0])
    )[:top]
    top_artists = [
        {"name": name, "minutes": milliseconds // MS_PER_MINUTE}
        for name, milliseconds in artist_rows
    ]

    track_rows = sorted(
        track_plays.items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    )[:top]
    top_tracks = [
        {"name": track, "artist": artist, "plays": plays_count}
        for (track, artist), plays_count in track_rows
    ]

    minutes_by_month = {
        f"{month:02d}": month_ms[month - 1] // MS_PER_MINUTE
        for month in range(1, 13)
    }

    return {
        "year": year,
        "minutes": total_ms // MS_PER_MINUTE,
        "top_artists": top_artists,
        "top_tracks": top_tracks,
        "minutes_by_month": minutes_by_month,
    }
