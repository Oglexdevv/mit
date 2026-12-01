#!/usr/bin/env python3
"""Task 2: the five most-listened artists for one week.

The input format is the same as in task 1:

    YYYY-MM-DD HH:MM | artist | track | seconds

Seconds are summed per artist first. Artists are ranked by those seconds and
their totals are converted to whole minutes by rounding down only for display.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

SECONDS_PER_MINUTE = 60
TOP_ARTIST_COUNT = 5


def parse_play_line(line: str, line_number: int) -> tuple[str, str, int]:
    """Parse one play line and return ``(artist, track, seconds)``.

    The line number is included in errors so a bad row can be found quickly.
    """
    parts = line.split(" | ")
    if len(parts) != 4:
        raise ValueError(
            f"line {line_number}: expected 4 fields separated by ' | ', "
            f"found {len(parts)}"
        )

    timestamp_text, artist, track, seconds_text = parts

    # The timestamp is not used for ranking, but validating it catches rows
    # that are malformed in a way the totals alone would not reveal.
    try:
        datetime.strptime(timestamp_text, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise ValueError(
            f"line {line_number}: invalid timestamp {timestamp_text!r}; "
            f"expected YYYY-MM-DD HH:MM"
        ) from exc

    if not artist.strip():
        raise ValueError(f"line {line_number}: artist is empty")
    if not track.strip():
        raise ValueError(f"line {line_number}: track is empty")

    try:
        seconds = int(seconds_text)
    except ValueError as exc:
        raise ValueError(
            f"line {line_number}: seconds must be a whole number, "
            f"got {seconds_text!r}"
        ) from exc

    if seconds < 0:
        raise ValueError(
            f"line {line_number}: seconds cannot be negative, got {seconds}"
        )

    return artist, track, seconds


def read_plays(path: Path) -> list[tuple[str, str, int]]:
    """Read every play from ``path``; reject blank or malformed lines."""
    plays: list[tuple[str, str, int]] = []
    with path.open("r", encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.rstrip("\n")
            if not line.strip():
                raise ValueError(f"line {line_number}: blank line is not a play")
            plays.append(parse_play_line(line, line_number))
    return plays


def artist_seconds(plays: list[tuple[str, str, int]]) -> dict[str, int]:
    """Add up the seconds listened to each artist."""
    totals: dict[str, int] = {}
    for artist, _track, seconds in plays:
        totals[artist] = totals.get(artist, 0) + seconds
    return totals


def top_artists(
    totals: dict[str, int], limit: int = TOP_ARTIST_COUNT
) -> list[tuple[str, int]]:
    """Return up to ``limit`` artists ordered by seconds, then by name.

    Ranking uses seconds rather than the rounded minute count so that two
    artists who display the same number of minutes are still ordered by their
    real listening time. Ties in seconds are broken by artist name ascending.
    """
    if limit < 0:
        raise ValueError("limit cannot be negative")
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return ordered[:limit]


def format_report(
    totals: dict[str, int], limit: int = TOP_ARTIST_COUNT
) -> str:
    """Build the numbered report shown by the task.

    If there are fewer than ``limit`` artists, only the existing ones are
    listed. An empty history still gets the header, with no rows below it.
    """
    lines = [f"Top {limit} artists:"]
    for rank, (artist, seconds) in enumerate(
        top_artists(totals, limit), start=1
    ):
        lines.append(f"{rank}. {artist}: {seconds // SECONDS_PER_MINUTE} min")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program and return a process exit code."""
    parser = argparse.ArgumentParser(
        description="Print the five most-listened artists from plays.txt."
    )
    parser.add_argument(
        "plays_file",
        nargs="?",
        type=Path,
        help="file to read (default: plays.txt next to this script)",
    )
    args = parser.parse_args(argv)

    path = args.plays_file
    if path is None:
        path = Path(__file__).resolve().with_name("plays.txt")

    try:
        plays = read_plays(path)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(format_report(artist_seconds(plays)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
