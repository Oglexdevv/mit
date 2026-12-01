"""Tests for task 1.

Run from this folder with:

    python -m unittest -v test_task1.py

The first tests use a tiny file whose answer can be checked by hand. The last
ones check the real plays.txt and the exact output required by TASK.md.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

# Make the test importable both from this folder and from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import task1  # noqa: E402  (import after the path adjustment)


HAND_MADE_PLAYS = """\
2026-03-09 16:30 | Artist B | Song 1 | 150
2026-03-09 16:33 | Artist A | Song 2 | 100
2026-03-09 16:36 | Artist A | Song 3 | 80
2026-03-09 16:39 | Artist B | Song 4 | 29
"""


class ParsePlayLineTests(unittest.TestCase):
    """The parser should accept the documented format and reject junk."""

    def test_parses_a_valid_line(self) -> None:
        artist, track, seconds = task1.parse_play_line(
            "2026-03-09 16:30 | Kite Theory | Stringless | 195", 1
        )
        self.assertEqual(artist, "Kite Theory")
        self.assertEqual(track, "Stringless")
        self.assertEqual(seconds, 195)

    def test_accepts_unicode_names(self) -> None:
        artist, track, seconds = task1.parse_play_line(
            "2026-03-14 22:12 | Zoë Mirel | Été Sans Fin | 190", 1
        )
        self.assertEqual(artist, "Zoë Mirel")
        self.assertEqual(track, "Été Sans Fin")
        self.assertEqual(seconds, 190)

    def test_rejects_wrong_number_of_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected 4 fields"):
            task1.parse_play_line("2026-03-09 16:30 | Kite Theory | 195", 7)

    def test_rejects_invalid_timestamp(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid timestamp"):
            task1.parse_play_line(
                "2026-13-09 16:30 | Kite Theory | Stringless | 195", 3
            )

    def test_rejects_empty_artist(self) -> None:
        with self.assertRaisesRegex(ValueError, "artist is empty"):
            task1.parse_play_line("2026-03-09 16:30 |  | Stringless | 195", 1)

    def test_rejects_empty_track(self) -> None:
        with self.assertRaisesRegex(ValueError, "track is empty"):
            task1.parse_play_line("2026-03-09 16:30 | Kite Theory |  | 195", 1)

    def test_rejects_non_integer_seconds(self) -> None:
        with self.assertRaisesRegex(ValueError, "whole number"):
            task1.parse_play_line(
                "2026-03-09 16:30 | Kite Theory | Stringless | 19.5", 1
            )

    def test_rejects_negative_seconds(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            task1.parse_play_line(
                "2026-03-09 16:30 | Kite Theory | Stringless | -1", 1
            )


class ReadPlaysTests(unittest.TestCase):
    """File-level behaviour, including empty and malformed files."""

    def _write(self, text: str) -> Path:
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".txt", delete=False
        )
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        with handle:
            handle.write(text)
        return Path(handle.name)

    def test_reads_hand_made_file(self) -> None:
        path = self._write(HAND_MADE_PLAYS)
        plays = task1.read_plays(path)
        self.assertEqual(len(plays), 4)
        self.assertEqual(plays[0], ("Artist B", "Song 1", 150))

    def test_empty_file_has_no_plays(self) -> None:
        self.assertEqual(task1.read_plays(self._write("")), [])

    def test_blank_line_is_rejected(self) -> None:
        path = self._write(HAND_MADE_PLAYS + "\n")
        with self.assertRaisesRegex(ValueError, "blank line"):
            task1.read_plays(path)


class AggregationTests(unittest.TestCase):
    """Totals, rounding and tie-breaking."""

    def test_hand_computed_report(self) -> None:
        plays = task1.read_plays(self._write_temp(HAND_MADE_PLAYS))

        totals = task1.artist_seconds(plays)
        self.assertEqual(totals, {"Artist A": 180, "Artist B": 179})

        winner = task1.top_artist(totals)
        self.assertEqual(winner, ("Artist A", 180))

        report = task1.format_report(sum(totals.values()), winner)
        self.assertEqual(
            report,
            "Minutes listened: 5\nTop artist: Artist A, 3 min",
        )

    def test_rounds_down(self) -> None:
        # 359 seconds is 5 minutes, not 6; 179 seconds is 2 minutes.
        report = task1.format_report(359, ("Artist B", 179))
        self.assertEqual(
            report,
            "Minutes listened: 5\nTop artist: Artist B, 2 min",
        )

    def test_tie_is_broken_by_artist_name(self) -> None:
        totals = {"Zed": 150, "Ada": 150}
        self.assertEqual(task1.top_artist(totals), ("Ada", 150))

    def test_empty_totals(self) -> None:
        self.assertIsNone(task1.top_artist({}))
        self.assertEqual(
            task1.format_report(0, None),
            "Minutes listened: 0\nTop artist: none, 0 min",
        )

    def _write_temp(self, text: str) -> Path:
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".txt", delete=False
        )
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        with handle:
            handle.write(text)
        return Path(handle.name)


class RealDataTests(unittest.TestCase):
    """The provided week must produce the output promised by TASK.md."""

    def test_real_file_totals_and_top_artist(self) -> None:
        data_path = Path(__file__).resolve().parent / "plays.txt"
        plays = task1.read_plays(data_path)
        totals = task1.artist_seconds(plays)

        self.assertEqual(len(plays), 217)
        self.assertEqual(sum(totals.values()), 38_753)
        self.assertEqual(task1.top_artist(totals), ("Velvet Arcade", 7_505))

    def test_real_file_exact_output(self) -> None:
        data_path = Path(__file__).resolve().parent / "plays.txt"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = task1.main([str(data_path)])

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            output.getvalue(),
            "Minutes listened: 645\nTop artist: Velvet Arcade, 125 min\n",
        )

    def test_missing_file_reports_an_error(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            exit_code = task1.main(["this-file-does-not-exist.txt"])

        self.assertEqual(exit_code, 1)
        self.assertIn("error:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
