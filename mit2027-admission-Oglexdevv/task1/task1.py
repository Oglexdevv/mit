#!/usr/bin/env python3
"""Task 1: total listening time and the most-listened artist for one week.

Each non-empty line of ``plays.txt`` has four fields separated by ``" | "``:

    YYYY-MM-DD HH:MM | artist | track | seconds

The program sums the seconds first, converts the total and the winning
artist's total to whole minutes by rounding down, and prints two lines.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

SECONDS_PER_MINUTE = 60


def parse_play_line(line: str, line_number: int) -> tuple[str, str, int]:
    """Parse one play line and return ``(artist, track, seconds)``.

    ``line_number`` is only used to build an error message that points at the
    bad line. A malformed line raises ``ValueError`` instead of being skipped,
    so a typo can never silently change the totals.
    """
    parts = line.split(" | ")
    if len(parts) != 4:
        raise ValueError(
            f"line {line_number}: expected 4 fields separated by ' | ', "
            f"found {len(parts)}"
        )

    timestamp_text, artist, track, seconds_text = parts

    # The date is not needed for the totals, but checking it catches rows that
    # are malformed in a way that would otherwise be easy to miss.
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
    """Read every play from ``path``.

    Blank lines are rejected: in a file where every line is a play, a blank
    line is more likely to be an accidental edit than something to ignore.
    """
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


def top_artist(totals: dict[str, int]) -> tuple[str, int] | None:
    """Return the artist with the most seconds, or ``None`` if there are none.

    Ties are broken by artist name in ascending Unicode order. The task does
    not define a tie rule, so a deterministic one is needed for repeatable
    output.
    """
    if not totals:
        return None
    return sorted(totals.items(), key=lambda item: (-item[1], item[0]))[0]


def format_report(
    total_seconds: int, winner: tuple[str, int] | None
) -> str:
    """Build the two-line report shown by the task."""
    total_minutes = total_seconds // SECONDS_PER_MINUTE
    if winner is None:
        # An empty history is unusual but valid; saying "none" is clearer than
        # crashing or inventing an artist.
        top_line = "Top artist: none, 0 min"
    else:
        artist, seconds = winner
        top_line = f"Top artist: {artist}, {seconds // SECONDS_PER_MINUTE} min"
    return f"Minutes listened: {total_minutes}\n{top_line}"


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program and return a process exit code."""
    parser = argparse.ArgumentParser(
        description="Print total minutes and the top artist from plays.txt."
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

    totals = artist_seconds(plays)
    total_seconds = sum(totals.values())
    winner = top_artist(totals)
    print(format_report(total_seconds, winner))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
