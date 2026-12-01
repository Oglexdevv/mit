#!/usr/bin/env python3
"""Task 3: build a year in music from a JSON listening history.

Usage:

    python task3.py history.json --year 2026 --top 5 --out year.json

A play counts only if it is a music track (not a podcast) and its
``ms_played`` is at least 30,000 milliseconds. Seconds are never rounded per
play: milliseconds are summed and only the final values are converted to whole
minutes by rounding down.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

MS_PER_MINUTE = 60_000
MIN_PLAY_MS = 30_000
DEFAULT_TOP = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class Play:
    """One history record, reduced to the fields this task needs."""

    played_at: datetime
    ms_played: int
    track: str | None
    artist: str | None

    @property
    def is_music(self) -> bool:
        """Return True for a music track and False for a podcast.

        The history uses ``null`` for both track and artist on podcast plays,
        so the presence of a track name is what separates the two kinds.
        """
        return self.track is not None


def parse_timestamp(value: object, record_number: int) -> datetime:
    """Parse a history timestamp, or raise a clear ``ValueError``.

    The format from TASK.md is strict: ``2026-02-01T08:21:10Z``. The date at
    the start of the string is the date of the play; because the format ends in
    ``Z`` there is no time-zone conversion to do.
    """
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
    """Return True if ``value`` is a string with at least one non-space char."""
    return isinstance(value, str) and bool(value.strip())


def parse_record(record: object, record_number: int) -> Play:
    """Validate one JSON record and turn it into a :class:`Play`.

    A music record must have a non-empty track name and artist name. A podcast
    record has ``null`` for both. Having only one of the two, or an empty
    string, is treated as malformed rather than silently ignored.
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


def load_history(path: Path) -> list[Play]:
    """Read and validate a history JSON file.

    The file must contain a JSON list. Every record is validated, including
    records for years other than the requested one, so a broken file is
    reported instead of producing a plausible-looking but wrong summary.
    """
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            raw_history = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc

    if not isinstance(raw_history, list):
        raise ValueError(
            f"{path}: expected a JSON list of records, "
            f"got {type(raw_history).__name__}"
        )

    return [
        parse_record(record, record_number)
        for record_number, record in enumerate(raw_history, start=1)
    ]


def build_year_summary(
    plays: list[Play], year: int, top: int = DEFAULT_TOP
) -> dict[str, object]:
    """Build the JSON-ready year summary for ``year``.

    Ranking uses raw milliseconds, while the displayed minutes are rounded
    down. This keeps the order truthful when two totals round to the same
    number of minutes. Equal values are ordered by name (and artist for tracks)
    so the output is deterministic.
    """
    if top < 0:
        raise ValueError("top cannot be negative")

    counted = [
        play
        for play in plays
        if play.played_at.year == year
        and play.is_music
        and play.ms_played >= MIN_PLAY_MS
    ]

    total_ms = 0
    artist_ms: dict[str, int] = {}
    track_plays: dict[tuple[str, str], int] = {}
    month_ms = [0] * 12

    for play in counted:
        # counted contains only music plays, so track and artist are set.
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


def year_argument(text: str) -> int:
    """Argparse type for a four-digit calendar year."""
    try:
        year = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("year must be a whole number") from exc
    if not 1 <= year <= 9999:
        raise argparse.ArgumentTypeError("year must be between 1 and 9999")
    return year


def top_argument(text: str) -> int:
    """Argparse type for a non-negative number of artists and tracks."""
    try:
        top = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "top must be a whole number"
        ) from exc
    if top < 0:
        raise argparse.ArgumentTypeError("top cannot be negative")
    return top


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program and return a process exit code."""
    parser = argparse.ArgumentParser(
        description="Summarise one year of an Arvenia music history."
    )
    parser.add_argument("history_file", type=Path, help="history JSON file")
    parser.add_argument(
        "--year", required=True, type=year_argument, help="year to summarise"
    )
    parser.add_argument(
        "--top",
        type=top_argument,
        default=DEFAULT_TOP,
        help=f"artists and tracks to list (default: {DEFAULT_TOP})",
    )
    parser.add_argument(
        "--out", type=Path, help="write JSON to this file instead of stdout"
    )
    args = parser.parse_args(argv)

    try:
        plays = load_history(args.history_file)
        summary = build_year_summary(plays, args.year, args.top)
        output = json.dumps(summary, ensure_ascii=False, indent=2)
        if args.out is None:
            print(output)
        else:
            args.out.write_text(output + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
