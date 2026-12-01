"""Tests for task 4.

Run from this folder with:

    python -m unittest -v test_task4.py

The HTTP tests start the real server on an ephemeral port and talk to it with
``urllib``. No third-party packages are needed.
"""

from __future__ import annotations

import json
import logging
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

import task4  # noqa: E402
import yearinmusic  # noqa: E402

# The real six-megabyte history belongs to task 3. The optional test below is
# skipped when task 4 is submitted or copied on its own, so this folder still
# has no dependency on its sibling.
TASK3_HISTORY = Path(__file__).resolve().parent.parent / "task3" / "history.json"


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


SMALL_HISTORY = [
    record("2026-01-01T00:00:00Z", 60_000, "Alpha Song", "Alpha"),
    record("2026-01-02T00:00:00Z", 60_000, "Alpha Song", "Alpha"),
    record("2026-02-01T00:00:00Z", 30_000, "Beta Song", "Beta"),
    record("2026-03-01T00:00:00Z", 29_999, "Too Short", "Beta"),
    record(
        "2026-04-01T00:00:00Z",
        500_000,
        None,
        None,
        episode_name="A podcast",
    ),
    record("2025-12-31T23:59:59Z", 600_000, "Old Song", "Old Artist"),
    record("2026-12-31T23:59:59Z", 30_000, "Beta Song", "Beta"),
]

SMALL_SUMMARY = {
    "year": 2026,
    "minutes": 3,
    "top_artists": [
        {"name": "Alpha", "minutes": 2},
        {"name": "Beta", "minutes": 1},
    ],
    "top_tracks": [
        {"name": "Alpha Song", "artist": "Alpha", "plays": 2},
        {"name": "Beta Song", "artist": "Beta", "plays": 2},
    ],
    "minutes_by_month": {
        "01": 2,
        "02": 0,
        "03": 0,
        "04": 0,
        "05": 0,
        "06": 0,
        "07": 0,
        "08": 0,
        "09": 0,
        "10": 0,
        "11": 0,
        "12": 0,
    },
}


class CoreTests(unittest.TestCase):
    """The aggregation shared by the JSON and HTML endpoints."""

    def test_small_history_matches_hand_computed_summary(self) -> None:
        plays = yearinmusic.parse_history(SMALL_HISTORY)
        self.assertEqual(
            yearinmusic.build_year_summary(plays, 2026, 5), SMALL_SUMMARY
        )

    def test_short_and_podcast_plays_are_excluded(self) -> None:
        summary = yearinmusic.build_year_summary(
            yearinmusic.parse_history(SMALL_HISTORY), 2026, 10
        )
        names = [track["name"] for track in summary["top_tracks"]]
        self.assertNotIn("Too Short", names)
        self.assertNotIn("A podcast", names)

    def test_other_years_are_excluded(self) -> None:
        summary = yearinmusic.build_year_summary(
            yearinmusic.parse_history(SMALL_HISTORY), 2026, 10
        )
        self.assertNotIn(
            "Old Song", [track["name"] for track in summary["top_tracks"]]
        )

    def test_top_limit_and_zero(self) -> None:
        plays = yearinmusic.parse_history(SMALL_HISTORY)
        self.assertEqual(
            len(yearinmusic.build_year_summary(plays, 2026, 1)["top_artists"]),
            1,
        )
        zero = yearinmusic.build_year_summary(plays, 2026, 0)
        self.assertEqual(zero["top_artists"], [])
        self.assertEqual(zero["top_tracks"], [])

    def test_ranking_uses_raw_milliseconds(self) -> None:
        history = [
            record("2026-01-01T00:00:00Z", 119_000, "Z Song", "Zulu"),
            record("2026-01-02T00:00:00Z", 61_000, "A Song", "Alpha"),
        ]
        summary = yearinmusic.build_year_summary(
            yearinmusic.parse_history(history), 2026, 5
        )
        self.assertEqual(
            [artist["name"] for artist in summary["top_artists"]],
            ["Zulu", "Alpha"],
        )

    def test_rejects_non_list_history(self) -> None:
        with self.assertRaisesRegex(ValueError, "JSON list"):
            yearinmusic.parse_history({"history": []})

    def test_rejects_bad_record_with_its_number(self) -> None:
        with self.assertRaisesRegex(ValueError, "record 2"):
            yearinmusic.parse_history(
                [
                    record("2026-01-01T00:00:00Z", 60_000, "Song", "Artist"),
                    record("bad", 60_000, "Song", "Artist"),
                ]
            )


class ServiceTestCase(unittest.TestCase):
    """Base class that runs one real HTTP server per test."""

    # Small by default so the oversized-upload test does not need to build a
    # huge body. The real-data test raises this for its six-megabyte file.
    max_body_bytes = 2 * 1024 * 1024

    def setUp(self) -> None:
        # The 500 tests deliberately corrupt files; their tracebacks are
        # expected and would only make the test output harder to read.
        logging.disable(logging.CRITICAL)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.server: task4.YearInMusicServer | None = None
        self.thread: threading.Thread | None = None
        self._start_server()

    def tearDown(self) -> None:
        self._stop_server()
        logging.disable(logging.NOTSET)

    def _start_server(self, max_body_bytes: int | None = None) -> None:
        """Start a quiet server on an arbitrary free port."""
        if max_body_bytes is None:
            max_body_bytes = self.max_body_bytes
        self.server = task4.create_server(
            "127.0.0.1",
            0,
            self.temporary.name,
            max_body_bytes=max_body_bytes,
            quiet=True,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"

    def _stop_server(self) -> None:
        """Stop the current server if it is running."""
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        if self.thread is not None:
            self.thread.join(timeout=5)
        self.server = None
        self.thread = None

    def _restart_server(self) -> None:
        """Restart against the same data directory."""
        self._stop_server()
        self._start_server()

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        """Make one HTTP request and return status, body and headers."""
        request = Request(
            self.base_url + path,
            data=body,
            method=method,
            headers=headers or {},
        )
        try:
            with urlopen(request, timeout=5) as response:
                return (
                    response.status,
                    response.read(),
                    dict(response.headers.items()),
                )
        except HTTPError as error:
            try:
                return error.code, error.read(), dict(error.headers.items())
            finally:
                error.close()

    def post_history(
        self, history: object, content_type: str = "application/json"
    ) -> tuple[int, dict[str, object], dict[str, str]]:
        """Upload a history and decode the JSON response."""
        status, body, headers = self.request(
            "POST",
            "/histories",
            json.dumps(history).encode("utf-8"),
            {"Content-Type": content_type},
        )
        return status, json.loads(body), headers

    def upload(self, history: object = SMALL_HISTORY) -> str:
        """Upload a valid history and return its id."""
        status, payload, _headers = self.post_history(history)
        self.assertEqual(status, 201)
        return str(payload["id"])

    def get_json(
        self, path: str
    ) -> tuple[int, dict[str, object], dict[str, str]]:
        """GET a path and decode a JSON response."""
        status, body, headers = self.request("GET", path)
        return status, json.loads(body), headers

    def assert_error(
        self, payload: dict[str, object], status: int, code: str
    ) -> None:
        """Check the consistent error envelope."""
        self.assertEqual(payload["error"]["status"], status)
        self.assertEqual(payload["error"]["code"], code)
        self.assertIsInstance(payload["error"]["message"], str)
        self.assertTrue(payload["error"]["message"])


class UploadTests(ServiceTestCase):
    """POST /histories and its validation errors."""

    def test_upload_returns_id_and_links(self) -> None:
        status, payload, headers = self.post_history(SMALL_HISTORY)
        self.assertEqual(status, 201)
        history_id = str(payload["id"])
        self.assertRegex(history_id, r"^[0-9a-f]{32}$")
        self.assertEqual(payload["record_count"], len(SMALL_HISTORY))
        self.assertEqual(payload["json_url"], f"/histories/{history_id}/year.json")
        self.assertEqual(payload["html_url"], f"/histories/{history_id}/year")
        self.assertEqual(payload["metadata_url"], f"/histories/{history_id}")
        self.assertEqual(headers.get("Location"), f"/histories/{history_id}")

    def test_upload_accepts_json_with_charset(self) -> None:
        status, payload, _headers = self.post_history(
            SMALL_HISTORY, content_type="application/json; charset=utf-8"
        )
        self.assertEqual(status, 201)
        self.assertIn("id", payload)

    def test_upload_accepts_empty_history(self) -> None:
        status, payload, _headers = self.post_history([])
        self.assertEqual(status, 201)
        self.assertEqual(payload["record_count"], 0)

    def test_invalid_json_is_400(self) -> None:
        status, body, _headers = self.request(
            "POST",
            "/histories",
            b"{not json",
            {"Content-Type": "application/json"},
        )
        payload = json.loads(body)
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_json")

    def test_non_list_history_is_400(self) -> None:
        status, payload, _headers = self.post_history({"history": []})
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_history")
        self.assertIn("JSON list", payload["error"]["message"])

    def test_bad_record_is_400_and_names_the_record(self) -> None:
        status, payload, _headers = self.post_history(
            [record("not-a-date", 60_000, "Song", "Artist")]
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_history")
        self.assertIn("record 1", payload["error"]["message"])

    def test_wrong_content_type_is_415(self) -> None:
        status, body, _headers = self.request(
            "POST",
            "/histories",
            b"[]",
            {"Content-Type": "text/plain"},
        )
        payload = json.loads(body)
        self.assertEqual(status, 415)
        self.assert_error(payload, 415, "unsupported_media_type")

    def test_oversized_body_is_413(self) -> None:
        self._stop_server()
        self._start_server(max_body_bytes=100)
        status, body, _headers = self.request(
            "POST",
            "/histories",
            json.dumps(SMALL_HISTORY).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        payload = json.loads(body)
        self.assertEqual(status, 413)
        self.assert_error(payload, 413, "payload_too_large")

    def test_missing_content_length_is_411(self) -> None:
        host, port = self.server.server_address[:2]
        raw_request = (
            "POST /histories HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Content-Type: application/json\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("ascii")
        with socket.create_connection((host, port), timeout=5) as connection:
            connection.sendall(raw_request)
            response = b""
            while True:
                chunk = connection.recv(65536)
                if not chunk:
                    break
                response += chunk
        self.assertTrue(response.startswith(b"HTTP/1.1 411"))
        self.assertIn(b"length_required", response)


class SummaryEndpointTests(ServiceTestCase):
    """JSON, HTML and metadata answers for a stored history."""

    def test_json_summary_matches_task_3_shape(self) -> None:
        history_id = self.upload()
        status, payload, headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&top=5"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, SMALL_SUMMARY)
        self.assertIn("application/json", headers.get("Content-Type", ""))

    def test_top_parameter(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&top=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["top_artists"]), 1)
        self.assertEqual(len(payload["top_tracks"]), 1)
        self.assertEqual(payload["top_artists"][0]["name"], "Alpha")

    def test_top_zero(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&top=0"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["top_artists"], [])
        self.assertEqual(payload["top_tracks"], [])

    def test_year_without_plays(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2024"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["minutes"], 0)
        self.assertEqual(payload["top_artists"], [])
        self.assertEqual(set(payload["minutes_by_month"].values()), {0})

    def test_html_page_contains_the_required_parts(self) -> None:
        history_id = self.upload()
        status, body, headers = self.request(
            "GET", f"/histories/{history_id}/year?year=2026&top=5"
        )
        text = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn('<span class="total-number">3</span>', text)
        self.assertIn("Top artists", text)
        self.assertIn("Top tracks", text)
        self.assertIn("Alpha", text)
        self.assertIn("Alpha Song", text)
        self.assertIn("Month by month", text)
        self.assertIn("Content-Security-Policy", headers)

    def test_html_escapes_uploaded_names(self) -> None:
        history = [
            record(
                "2026-01-01T00:00:00Z",
                60_000,
                "<script>alert(1)</script>",
                "A & B",
            )
        ]
        history_id = self.upload(history)
        status, body, _headers = self.request(
            "GET", f"/histories/{history_id}/year?year=2026"
        )
        text = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", text)
        self.assertIn("A &amp; B", text)
        self.assertNotIn("<script>alert(1)</script>", text)

    def test_unicode_survives_json_and_html(self) -> None:
        history = [
            record(
                "2026-01-01T00:00:00Z",
                60_000,
                "Été Sans Fin",
                "Zoë Mirel",
            )
        ]
        history_id = self.upload(history)
        _status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026"
        )
        self.assertEqual(payload["top_tracks"][0]["name"], "Été Sans Fin")
        _status, body, _headers = self.request(
            "GET", f"/histories/{history_id}/year?year=2026"
        )
        self.assertIn("Été Sans Fin", body.decode("utf-8"))

    def test_metadata_endpoint(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(f"/histories/{history_id}")
        self.assertEqual(status, 200)
        self.assertEqual(payload["id"], history_id)
        self.assertEqual(payload["record_count"], len(SMALL_HISTORY))
        self.assertEqual(payload["json_url"], f"/histories/{history_id}/year.json")

    def test_history_survives_a_restart(self) -> None:
        history_id = self.upload()
        self._restart_server()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, SMALL_SUMMARY)
        self.assertTrue(
            (Path(self.temporary.name) / f"{history_id}.json").is_file()
        )


class ErrorTests(ServiceTestCase):
    """Wrong requests must answer with a status and a useful message."""

    def test_missing_year_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "missing_year")

    def test_blank_year_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year="
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "missing_year")

    def test_non_numeric_year_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=twenty-six"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_year")

    def test_out_of_range_year_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=0"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_year")

    def test_duplicate_year_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&year=2025"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "duplicate_parameter")

    def test_negative_top_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&top=-1"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_top")

    def test_non_numeric_top_is_400(self) -> None:
        history_id = self.upload()
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026&top=many"
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, 400, "invalid_top")

    def test_unknown_id_is_404(self) -> None:
        status, payload, _headers = self.get_json(
            "/histories/" + "f" * 32 + "/year.json?year=2026"
        )
        self.assertEqual(status, 404)
        self.assert_error(payload, 404, "history_not_found")

    def test_invalid_id_is_404(self) -> None:
        status, payload, _headers = self.get_json(
            "/histories/not-an-id/year.json?year=2026"
        )
        self.assertEqual(status, 404)
        self.assert_error(payload, 404, "history_not_found")

    def test_unknown_path_is_404(self) -> None:
        status, payload, _headers = self.get_json("/nope")
        self.assertEqual(status, 404)
        self.assert_error(payload, 404, "not_found")

    def test_get_histories_is_405(self) -> None:
        status, body, _headers = self.request("GET", "/histories")
        payload = json.loads(body)
        self.assertEqual(status, 405)
        self.assert_error(payload, 405, "method_not_allowed")

    def test_post_to_year_page_is_405(self) -> None:
        history_id = self.upload()
        status, body, _headers = self.request(
            "POST",
            f"/histories/{history_id}/year",
            b"",
            {"Content-Type": "application/json"},
        )
        payload = json.loads(body)
        self.assertEqual(status, 405)
        self.assert_error(payload, 405, "method_not_allowed")

    def test_put_is_405_with_allow_header(self) -> None:
        status, body, headers = self.request("PUT", "/histories", b"[]")
        payload = json.loads(body)
        self.assertEqual(status, 405)
        self.assert_error(payload, 405, "method_not_allowed")
        self.assertIn("POST", headers.get("Allow", ""))

    def test_corrupt_stored_file_is_500(self) -> None:
        history_id = self.upload()
        path = Path(self.temporary.name) / f"{history_id}.json"
        path.write_text("{broken", encoding="utf-8")
        status, payload, _headers = self.get_json(f"/histories/{history_id}")
        self.assertEqual(status, 500)
        self.assert_error(payload, 500, "storage_error")

    def test_corrupt_stored_record_is_500(self) -> None:
        history_id = self.upload()
        path = Path(self.temporary.name) / f"{history_id}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["history"] = [{"ts": "bad"}]
        path.write_text(json.dumps(document), encoding="utf-8")
        status, payload, _headers = self.get_json(
            f"/histories/{history_id}/year.json?year=2026"
        )
        self.assertEqual(status, 500)
        self.assert_error(payload, 500, "stored_history_invalid")


class RealDataTests(ServiceTestCase):
    """Optional sanity check with the real history provided for task 3."""

    max_body_bytes = 10 * 1024 * 1024

    def setUp(self) -> None:
        if not TASK3_HISTORY.is_file():
            self.skipTest(f"{TASK3_HISTORY} is not available")
        super().setUp()

    def test_real_history_2026_end_to_end(self) -> None:
        raw_history = TASK3_HISTORY.read_bytes()
        status, body, _headers = self.request(
            "POST",
            "/histories",
            raw_history,
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 201)
        upload = json.loads(body)
        self.assertEqual(upload["record_count"], 14_772)
        history_id = upload["id"]

        status, body, _headers = self.request(
            "GET", f"/histories/{history_id}/year.json?year=2026&top=5"
        )
        self.assertEqual(status, 200)
        summary = json.loads(body)
        self.assertEqual(summary["minutes"], 41_330)
        self.assertEqual(
            summary["top_artists"][0],
            {"name": "The Copper Foxes", "minutes": 4208},
        )
        self.assertEqual(
            summary["top_tracks"][0],
            {
                "name": "Cold Coffee",
                "artist": "The Copper Foxes",
                "plays": 296,
            },
        )
        self.assertEqual(len(summary["minutes_by_month"]), 12)
        self.assertEqual(sum(summary["minutes_by_month"].values()), 41_322)

        status, payload, _headers = self.get_json(
            f"/histories/{history_id}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["record_count"], 14_772)

        status, body, _headers = self.request(
            "GET", f"/histories/{history_id}/year?year=2026&top=5"
        )
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        self.assertIn("41,330", text)
        self.assertIn("The Copper Foxes", text)
        self.assertIn("Cold Coffee", text)


class PageTests(ServiceTestCase):
    """The upload page and health check."""

    def test_home_page(self) -> None:
        status, body, headers = self.request("GET", "/")
        text = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("Upload a history", text)
        self.assertIn('id="upload-form"', text)

    def test_health(self) -> None:
        status, payload, _headers = self.get_json("/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
