"""Tests for task 2.

Run from this folder with:

    python -m unittest -v test_task2.py
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import task2  # noqa: E402  (import after the path adjustment)


HAND_MADE_PLAYS = """\
2026-03-09 16:30 | Artist B | Song 1 | 150
2026-03-09 16:33 | Artist A | Song 2 | 100
2026-03-09 16:36 | Artist A | Song 3 | 80
2026-03-09 16:39 | Artist C | Song 4 | 120
2026-03-09 16:42 | Artist D | Song 5 | 60
2026-03-09 16:45 | Artist E | Song 6 | 60
2026-03-09 16:48 | Artist F | Song 7 | 30
"""


def write_temp(test_case: unittest.TestCase, text: str) -> Path:
    """Write ``text`` to a temporary file and delete it after the test."""
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".txt", delete=False
    )
    test_case.addCleanup(Path(handle.name).unlink, missing_ok=True)
    with handle:
        handle.write(text)
    return Path(handle.name)


class ParsePlayLineTests(unittest.TestCase):
    """The parser accepts valid rows and rejects malformed ones."""

    def test_parses_a_valid_line(self) -> None:
        self.assertEqual(
            task2.parse_play_line(
                "2026-03-09 16:30 | Kite Theory | Stringless | 195", 1
            ),
            ("Kite Theory", "Stringless", 195),
        )

    def test_accepts_unicode_names(self) -> None:
        self.assertEqual(
            task2.parse_play_line(
                "2026-03-14 22:12 | Zoë Mirel | Été Sans Fin | 190", 1
            ),
            ("Zoë Mirel", "Été Sans Fin", 190),
        )

    def test_rejects_wrong_number_of_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected 4 fields"):
            task2.parse_play_line("2026-03-09 16:30 | Kite Theory | 195", 2)

    def test_rejects_invalid_timestamp(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid timestamp"):
            task2.parse_play_line(
                "not-a-date | Kite Theory | Stringless | 195", 2
            )

    def test_rejects_negative_seconds(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            task2.parse_play_line(
                "2026-03-09 16:30 | Kite Theory | Stringless | -5", 2
            )

    def test_rejects_non_integer_seconds(self) -> None:
        with self.assertRaisesRegex(ValueError, "whole number"):
            task2.parse_play_line(
                "2026-03-09 16:30 | Kite Theory | Stringless | many", 2
            )


class AggregationTests(unittest.TestCase):
    """Ranking, rounding, ties and short inputs."""

    def test_hand_computed_totals(self) -> None:
        plays = task2.read_plays(write_temp(self, HAND_MADE_PLAYS))
        totals = task2.artist_seconds(plays)
        self.assertEqual(
            totals,
            {
                "Artist A": 180,
                "Artist B": 150,
                "Artist C": 120,
                "Artist D": 60,
                "Artist E": 60,
                "Artist F": 30,
            },
        )

    def test_hand_computed_report(self) -> None:
        plays = task2.read_plays(write_temp(self, HAND_MADE_PLAYS))
        report = task2.format_report(task2.artist_seconds(plays))
        self.assertEqual(
            report,
            "Top 5 artists:\n"
            "1. Artist A: 3 min\n"
            "2. Artist B: 2 min\n"
            "3. Artist C: 2 min\n"
            "4. Artist D: 1 min\n"
            "5. Artist E: 1 min",
        )

    def test_ranking_uses_seconds_not_rounded_minutes(self) -> None:
        # Both display as 1 minute, but 119 seconds is more listening than 61.
        # Alphabetical order would wrongly put Alpha first if minutes were used
        # as the sort key.
        totals = {"Alpha": 61, "Zulu": 119}
        self.assertEqual(
            task2.top_artists(totals, 2),
            [("Zulu", 119), ("Alpha", 61)],
        )

    def test_tie_in_seconds_is_broken_by_name(self) -> None:
        totals = {"Zed": 150, "Ada": 150}
        self.assertEqual(
            task2.top_artists(totals, 2), [("Ada", 150), ("Zed", 150)]
        )

    def test_fewer_than_five_artists(self) -> None:
        report = task2.format_report({"Only One": 90})
        self.assertEqual(
            report, "Top 5 artists:\n1. Only One: 1 min"
        )

    def test_empty_history(self) -> None:
        self.assertEqual(task2.top_artists({}), [])
        self.assertEqual(task2.format_report({}), "Top 5 artists:")

    def test_limit_zero(self) -> None:
        self.assertEqual(task2.top_artists({"Ada": 10}, 0), [])

    def test_negative_limit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            task2.top_artists({"Ada": 10}, -1)


class RealDataTests(unittest.TestCase):
    """The provided week must produce the output promised by TASK.md."""

    def test_real_file_exact_output(self) -> None:
        data_path = Path(__file__).resolve().parent / "plays.txt"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = task2.main([str(data_path)])

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            output.getvalue(),
            "Top 5 artists:\n"
            "1. Velvet Arcade: 125 min\n"
            "2. Cleo Wren: 56 min\n"
            "3. Lumi Starling: 42 min\n"
            "4. The Copper Foxes: 35 min\n"
            "5. Aurelio Banks: 30 min\n",
        )

    def test_real_file_rank_order_is_correct(self) -> None:
        data_path = Path(__file__).resolve().parent / "plays.txt"
        totals = task2.artist_seconds(task2.read_plays(data_path))
        ordered = task2.top_artists(totals, 10)
        seconds = [value for _name, value in ordered]
        self.assertEqual(seconds, sorted(seconds, reverse=True))


if __name__ == "__main__":
    unittest.main()
