"""Tests for task 3.

Run from this folder with:

    python -m unittest -v test_task3.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import task3  # noqa: E402  (import after the path adjustment)


def record(
    ts: str,
    ms_played: int,
    track: str | None,
    artist: str | None,
    **extra: object,
) -> dict[str, object]:
    """Build a minimal history record for the tests."""
    data: dict[str, object] = {
        "ts": ts,
        "ms_played": ms_played,
        "master_metadata_track_name": track,
        "master_metadata_album_artist_name": artist,
    }
    data.update(extra)
    return data


# A small history with a known answer. It deliberately contains every trap
# from the real file: a short play, a podcast, plays outside 2026, a track name
# reused by another artist, a long skipped play, and a month whose floored
# minutes differ from the total.
HAND_RECORDS = [
    record("2026-01-01T00:00:00Z", 60_000, "Alpha Song", "Alpha"),
    record("2026-01-31T23:59:59Z", 60_000, "Alpha Song", "Alpha"),
    record("2026-02-01T00:00:00Z", 30_000, "Beta Song", "Beta"),
    record("2026-03-01T00:00:00Z", 29_999, "Too Short", "Alpha"),
    record(
        "2026-04-01T00:00:00Z",
        500_000,
        None,
        None,
        episode_name="A podcast",
    ),
    record("2025-12-31T23:59:59Z", 600_000, "Old Song", "Old Artist"),
    record("2027-01-01T00:00:00Z", 600_000, "New Song", "New Artist"),
    record("2026-12-31T23:59:59Z", 30_000, "Beta Song", "Beta"),
    record("2026-05-01T00:00:00Z", 30_000, "Gamma Song", "Gamma"),
    record("2026-05-02T00:00:00Z", 30_000, "Alpha Song", "Other Artist"),
    record(
        "2026-06-01T00:00:00Z",
        120_000,
        "Skipped Song",
        "Gamma",
        skipped=True,
    ),
]

HAND_SUMMARY = {
    "year": 2026,
    "minutes": 6,
    "top_artists": [
        {"name": "Gamma", "minutes": 2},
        {"name": "Alpha", "minutes": 2},
        {"name": "Beta", "minutes": 1},
        {"name": "Other Artist", "minutes": 0},
    ],
    "top_tracks": [
        {"name": "Alpha Song", "artist": "Alpha", "plays": 2},
        {"name": "Beta Song", "artist": "Beta", "plays": 2},
        {"name": "Alpha Song", "artist": "Other Artist", "plays": 1},
        {"name": "Gamma Song", "artist": "Gamma", "plays": 1},
        {"name": "Skipped Song", "artist": "Gamma", "plays": 1},
    ],
    "minutes_by_month": {
        "01": 2,
        "02": 0,
        "03": 0,
        "04": 0,
        "05": 1,
        "06": 2,
        "07": 0,
        "08": 0,
        "09": 0,
        "10": 0,
        "11": 0,
        "12": 0,
    },
}


def write_json_temp(
    test_case: unittest.TestCase, value: object, encoding: str = "utf-8"
) -> Path:
    """Write ``value`` as JSON to a temporary file and remove it afterwards."""
    handle = tempfile.NamedTemporaryFile(
        "w", encoding=encoding, suffix=".json", delete=False
    )
    test_case.addCleanup(Path(handle.name).unlink, missing_ok=True)
    with handle:
        json.dump(value, handle)
    return Path(handle.name)


class ParseRecordTests(unittest.TestCase):
    """Validation of individual records."""

    def test_parses_music_record(self) -> None:
        play = task3.parse_record(
            record("2026-02-01T08:21:10Z", 190_850, "Song", "Artist"), 1
        )
        self.assertEqual(play.played_at.year, 2026)
        self.assertEqual(play.ms_played, 190_850)
        self.assertTrue(play.is_music)

    def test_parses_podcast_record(self) -> None:
        play = task3.parse_record(
            record("2026-02-01T08:21:10Z", 500_000, None, None), 1
        )
        self.assertFalse(play.is_music)

    def test_accepts_unicode_names(self) -> None:
        play = task3.parse_record(
            record("2026-02-01T08:21:10Z", 60_000, "Été Sans Fin", "Zoë Mirel"),
            1,
        )
        self.assertEqual(play.track, "Été Sans Fin")
        self.assertEqual(play.artist, "Zoë Mirel")

    def test_rejects_timestamp_that_is_not_a_string(self) -> None:
        with self.assertRaisesRegex(ValueError, "ts must be a string"):
            task3.parse_record(
                record(20260201, 60_000, "Song", "Artist"), 4
            )

    def test_rejects_timestamp_with_wrong_format(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid ts"):
            task3.parse_record(
                record("2026-02-01 08:21:10", 60_000, "Song", "Artist"), 4
            )

    def test_rejects_timestamp_with_milliseconds(self) -> None:
        # TASK.md fixes the format; being strict avoids guessing a time zone.
        with self.assertRaisesRegex(ValueError, "invalid ts"):
            task3.parse_record(
                record(
                    "2026-02-01T08:21:10.123Z", 60_000, "Song", "Artist"
                ),
                4,
            )

    def test_rejects_negative_ms(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", -1, "Song", "Artist"), 1
            )

    def test_rejects_bool_ms(self) -> None:
        with self.assertRaisesRegex(ValueError, "ms_played must be"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", True, "Song", "Artist"), 1
            )

    def test_rejects_string_ms(self) -> None:
        with self.assertRaisesRegex(ValueError, "ms_played must be"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", "60000", "Song", "Artist"), 1
            )

    def test_rejects_track_without_artist(self) -> None:
        with self.assertRaisesRegex(ValueError, "both be non-empty"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", 60_000, "Song", None), 1
            )

    def test_rejects_artist_without_track(self) -> None:
        with self.assertRaisesRegex(ValueError, "both be non-empty"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", 60_000, None, "Artist"), 1
            )

    def test_rejects_empty_strings(self) -> None:
        with self.assertRaisesRegex(ValueError, "both be non-empty"):
            task3.parse_record(
                record("2026-02-01T08:21:10Z", 60_000, "  ", "Artist"), 1
            )

    def test_rejects_non_object_record(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected a JSON object"):
            task3.parse_record([], 1)


class LoadHistoryTests(unittest.TestCase):
    """File-level JSON handling."""

    def test_loads_a_list(self) -> None:
        path = write_json_temp(self, HAND_RECORDS)
        plays = task3.load_history(path)
        self.assertEqual(len(plays), len(HAND_RECORDS))

    def test_accepts_a_utf8_bom(self) -> None:
        path = write_json_temp(self, HAND_RECORDS, encoding="utf-8-sig")
        self.assertEqual(len(task3.load_history(path)), len(HAND_RECORDS))

    def test_rejects_invalid_json(self) -> None:
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".json", delete=False
        )
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        with handle:
            handle.write("{not json")
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            task3.load_history(Path(handle.name))

    def test_rejects_non_list_top_level(self) -> None:
        path = write_json_temp(self, {"records": []})
        with self.assertRaisesRegex(ValueError, "expected a JSON list"):
            task3.load_history(path)


class BuildSummaryTests(unittest.TestCase):
    """The hand-computed summary and the rounding/ranking rules."""

    def setUp(self) -> None:
        self.plays = [task3.parse_record(r, i) for i, r in enumerate(HAND_RECORDS, 1)]

    def test_hand_computed_summary(self) -> None:
        self.assertEqual(
            task3.build_year_summary(self.plays, 2026, 5), HAND_SUMMARY
        )

    def test_month_totals_are_rounded_separately(self) -> None:
        summary = task3.build_year_summary(self.plays, 2026, 5)
        # 360,000 ms is 6 minutes in total, but February's 30,000 ms becomes
        # 0 minutes on its own, so the months add up to only 5.
        self.assertEqual(summary["minutes"], 6)
        self.assertEqual(sum(summary["minutes_by_month"].values()), 5)

    def test_top_limit(self) -> None:
        summary = task3.build_year_summary(self.plays, 2026, 2)
        self.assertEqual(len(summary["top_artists"]), 2)
        self.assertEqual(len(summary["top_tracks"]), 2)
        self.assertEqual(summary["top_artists"][0]["name"], "Gamma")
        self.assertEqual(summary["top_tracks"][0]["name"], "Alpha Song")

    def test_top_zero_gives_empty_lists(self) -> None:
        summary = task3.build_year_summary(self.plays, 2026, 0)
        self.assertEqual(summary["top_artists"], [])
        self.assertEqual(summary["top_tracks"], [])
        self.assertEqual(summary["minutes"], 6)

    def test_negative_top_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            task3.build_year_summary(self.plays, 2026, -1)

    def test_year_without_plays(self) -> None:
        summary = task3.build_year_summary(self.plays, 2024, 5)
        self.assertEqual(summary["minutes"], 0)
        self.assertEqual(summary["top_artists"], [])
        self.assertEqual(summary["top_tracks"], [])
        self.assertEqual(
            summary["minutes_by_month"],
            {f"{month:02d}": 0 for month in range(1, 13)},
        )

    def test_empty_history(self) -> None:
        summary = task3.build_year_summary([], 2026, 5)
        self.assertEqual(summary["minutes"], 0)
        self.assertEqual(summary["top_artists"], [])
        self.assertEqual(summary["top_tracks"], [])

    def test_thirty_seconds_counts_and_one_less_does_not(self) -> None:
        plays = [
            task3.parse_record(
                record("2026-01-01T00:00:00Z", 30_000, "At Limit", "A"), 1
            ),
            task3.parse_record(
                record("2026-01-01T00:00:01Z", 29_999, "Below", "B"), 2
            ),
        ]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(summary["minutes"], 0)
        self.assertEqual(summary["top_tracks"][0]["name"], "At Limit")
        self.assertEqual(len(summary["top_tracks"]), 1)

    def test_year_boundaries(self) -> None:
        plays = [
            task3.parse_record(
                record("2025-12-31T23:59:59Z", 60_000, "Old", "A"), 1
            ),
            task3.parse_record(
                record("2026-01-01T00:00:00Z", 60_000, "New", "B"), 2
            ),
            task3.parse_record(
                record("2026-12-31T23:59:59Z", 60_000, "End", "C"), 3
            ),
            task3.parse_record(
                record("2027-01-01T00:00:00Z", 60_000, "Future", "D"), 4
            ),
        ]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(summary["minutes"], 2)
        self.assertEqual(
            [item["name"] for item in summary["top_tracks"]], ["End", "New"]
        )

    def test_duplicate_records_count_separately(self) -> None:
        one = record("2026-01-01T00:00:00Z", 60_000, "Same", "Artist")
        plays = [task3.parse_record(one, 1), task3.parse_record(one, 2)]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(summary["minutes"], 2)
        self.assertEqual(summary["top_tracks"][0]["plays"], 2)

    def test_ranking_uses_raw_milliseconds(self) -> None:
        # Both artists display one minute; the raw totals put Zulu first.
        # Sorting by displayed minutes and then by name would put Alpha first.
        plays = [
            task3.parse_record(
                record("2026-01-01T00:00:00Z", 119_000, "Z Song", "Zulu"), 1
            ),
            task3.parse_record(
                record("2026-01-02T00:00:00Z", 61_000, "A Song", "Alpha"), 2
            ),
        ]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(
            [item["name"] for item in summary["top_artists"]],
            ["Zulu", "Alpha"],
        )

    def test_artist_tie_is_broken_by_name(self) -> None:
        plays = [
            task3.parse_record(
                record("2026-01-01T00:00:00Z", 60_000, "Z Song", "Zed"), 1
            ),
            task3.parse_record(
                record("2026-01-02T00:00:00Z", 60_000, "A Song", "Ada"), 2
            ),
        ]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(
            [item["name"] for item in summary["top_artists"]], ["Ada", "Zed"]
        )

    def test_track_tie_is_broken_by_name_then_artist(self) -> None:
        plays = [
            task3.parse_record(
                record("2026-01-01T00:00:00Z", 60_000, "Same", "Zed"), 1
            ),
            task3.parse_record(
                record("2026-01-02T00:00:00Z", 60_000, "Same", "Ada"), 2
            ),
            task3.parse_record(
                record("2026-01-03T00:00:00Z", 60_000, "Ahead", "Zed"), 3
            ),
        ]
        summary = task3.build_year_summary(plays, 2026, 5)
        self.assertEqual(
            [
                (item["name"], item["artist"])
                for item in summary["top_tracks"]
            ],
            [("Ahead", "Zed"), ("Same", "Ada"), ("Same", "Zed")],
        )


class CommandLineTests(unittest.TestCase):
    """End-to-end checks of the required command line."""

    def test_writes_the_expected_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            history_path = folder / "history.json"
            out_path = folder / "year.json"
            history_path.write_text(
                json.dumps(HAND_RECORDS), encoding="utf-8"
            )

            exit_code = task3.main(
                [
                    str(history_path),
                    "--year",
                    "2026",
                    "--top",
                    "5",
                    "--out",
                    str(out_path),
                ]
            )

            self.assertEqual(exit_code, 0)
            written = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(written, HAND_SUMMARY)

    def test_prints_json_to_stdout_without_out(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text(
                json.dumps(HAND_RECORDS, ensure_ascii=False), encoding="utf-8"
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exit_code = task3.main(
                    [str(history_path), "--year", "2026", "--top", "5"]
                )

            self.assertEqual(exit_code, 0)
            self.assertEqual(json.loads(output.getvalue()), HAND_SUMMARY)

    def test_unicode_is_written_readably(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text(
                json.dumps(
                    [
                        record(
                            "2026-01-01T00:00:00Z",
                            60_000,
                            "Été Sans Fin",
                            "Zoë Mirel",
                        )
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exit_code = task3.main([str(history_path), "--year", "2026"])

            self.assertEqual(exit_code, 0)
            self.assertIn("Été Sans Fin", output.getvalue())
            self.assertIn("Zoë Mirel", output.getvalue())
            self.assertNotIn("\\u00c9", output.getvalue())

    def test_missing_year_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text("[]", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as context:
                    task3.main([str(history_path)])
            self.assertEqual(context.exception.code, 2)
            self.assertIn("--year", stderr.getvalue())

    def test_negative_top_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text("[]", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as context:
                    task3.main(
                        [str(history_path), "--year", "2026", "--top", "-1"]
                    )
            self.assertEqual(context.exception.code, 2)

    def test_invalid_year_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text("[]", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as context:
                    task3.main(
                        [str(history_path), "--year", "not-a-year"]
                    )
            self.assertEqual(context.exception.code, 2)

    def test_bad_history_file_returns_one(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            history_path = Path(temporary) / "history.json"
            history_path.write_text("{not json", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                exit_code = task3.main(
                    [str(history_path), "--year", "2026"]
                )
            self.assertEqual(exit_code, 1)
            self.assertIn("error:", stderr.getvalue())

    def test_unwritable_out_path_returns_one(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            history_path = folder / "history.json"
            history_path.write_text("[]", encoding="utf-8")
            out_path = folder / "missing-folder" / "year.json"
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                exit_code = task3.main(
                    [
                        str(history_path),
                        "--year",
                        "2026",
                        "--out",
                        str(out_path),
                    ]
                )
            self.assertEqual(exit_code, 1)
            self.assertIn("error:", stderr.getvalue())


class RealDataTests(unittest.TestCase):
    """The real history must reproduce the exact answer in TASK.md."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.history_path = Path(__file__).resolve().parent / "history.json"
        cls.plays = task3.load_history(cls.history_path)

    def test_record_count(self) -> None:
        self.assertEqual(len(self.plays), 14_772)

    def test_2026_summary_matches_task(self) -> None:
        expected = {
            "year": 2026,
            "minutes": 41_330,
            "top_artists": [
                {"name": "The Copper Foxes", "minutes": 4_208},
                {"name": "Selene Oaks", "minutes": 2_738},
                {"name": "DJ Parallax", "minutes": 2_302},
                {"name": "Ember & Ash", "minutes": 2_092},
                {"name": "Nova Rell", "minutes": 1_920},
            ],
            "top_tracks": [
                {
                    "name": "Cold Coffee",
                    "artist": "The Copper Foxes",
                    "plays": 296,
                },
                {"name": "Moonwater", "artist": "Selene Oaks", "plays": 272},
                {"name": "Lowlight", "artist": "DJ Parallax", "plays": 204},
                {
                    "name": "Phoenix Road",
                    "artist": "Ember & Ash",
                    "plays": 184,
                },
                {
                    "name": "Run the Hill",
                    "artist": "The Copper Foxes",
                    "plays": 160,
                },
            ],
            "minutes_by_month": {
                "01": 3_498,
                "02": 2_785,
                "03": 3_693,
                "04": 3_232,
                "05": 3_730,
                "06": 3_872,
                "07": 3_298,
                "08": 3_524,
                "09": 3_409,
                "10": 2_879,
                "11": 3_682,
                "12": 3_720,
            },
        }
        self.assertEqual(task3.build_year_summary(self.plays, 2026, 5), expected)

    def test_month_flooring_is_intentionally_not_the_total(self) -> None:
        summary = task3.build_year_summary(self.plays, 2026, 5)
        # TASK.md expects both values. They differ because each month is
        # rounded down separately, discarding a fraction of a minute every
        # month.
        self.assertEqual(summary["minutes"], 41_330)
        self.assertEqual(sum(summary["minutes_by_month"].values()), 41_322)

    def test_other_years_are_filtered(self) -> None:
        summary_2025 = task3.build_year_summary(self.plays, 2025, 5)
        summary_2027 = task3.build_year_summary(self.plays, 2027, 5)
        self.assertEqual(summary_2025["minutes"], 1_709)
        self.assertEqual(summary_2027["minutes"], 514)


if __name__ == "__main__":
    unittest.main()
