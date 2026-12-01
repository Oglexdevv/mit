#!/usr/bin/env python3
"""Task 4: a small web service for a year in music.

Start it with:

    python task4.py

It listens on http://127.0.0.1:8000 by default. Uploaded histories are stored
as JSON files in the data directory, so they survive a restart. The service
uses only the Python standard library.

Endpoints:

    GET  /                                   upload page
    POST /histories                          validate and store a history
    GET  /histories/{id}                     metadata for a stored history
    GET  /histories/{id}/year?year=YYYY      HTML year summary
    GET  /histories/{id}/year.json?year=YYYY JSON year summary
    GET  /health                             liveness check
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from webpage import render_home_page, render_year_page
from yearinmusic import DEFAULT_TOP, build_year_summary, parse_history

DEFAULT_PORT = 8000
DEFAULT_MAX_UPLOAD_MB = 50
HISTORY_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
HTML_SECURITY_HEADERS = {
    # The pages use inline CSS and, on the upload page, one inline script.
    # Nothing is loaded from another origin.
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; connect-src 'self'; "
        "img-src 'self' data:; form-action 'self'; base-uri 'none'"
    ),
    "X-Frame-Options": "DENY",
}
JSON_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class HistoryNotFoundError(Exception):
    """Raised when a history id has no stored file."""


class HttpError(Exception):
    """An error that should be returned to the client as a JSON response."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Store the HTTP status, machine code, message and extra headers."""
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}


def atomic_write_json(path: Path, value: object) -> None:
    """Write JSON to ``path`` atomically.

    The data is written and flushed to a temporary file in the same directory,
    then moved over the destination with ``os.replace``. A reader therefore
    sees either the old complete file or the new complete file, never a
    half-written upload.
    """
    descriptor: int | None = None
    temporary_path: Path | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        temporary_path = Path(temporary_name)
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline="\n"
        ) as file:
            descriptor = None  # the file object now owns the descriptor
            json.dump(value, file, ensure_ascii=False, separators=(",", ":"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                # A leftover temporary file is harmless; the real file was
                # never replaced, so the save still counts as failed.
                pass


def utc_now_text() -> str:
    """Return the current UTC time in the same ``...Z`` style as the history."""
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


class HistoryStore:
    """A directory of JSON files, one per uploaded history."""

    def __init__(self, data_dir: str | Path) -> None:
        """Create the data directory if it does not exist yet."""
        self.data_dir = Path(data_dir).expanduser().resolve()
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise OSError(
                f"cannot create data directory {self.data_dir}: {exc}"
            ) from exc

    def _path_for(self, history_id: str) -> Path:
        """Return the file path for a valid id, or raise not-found.

        The regular expression is a security boundary: it prevents values such
        as ``../../secrets`` from becoming file paths.
        """
        if not HISTORY_ID_PATTERN.fullmatch(history_id):
            raise HistoryNotFoundError(f"No history with id {history_id!r}.")
        return self.data_dir / f"{history_id}.json"

    def save(self, history: list[dict[str, object]]) -> dict[str, object]:
        """Store a history under a new random id and return its document."""
        history_id = ""
        path: Path | None = None
        for _attempt in range(10):
            candidate = secrets.token_hex(16)
            candidate_path = self.data_dir / f"{candidate}.json"
            if not candidate_path.exists():
                history_id = candidate
                path = candidate_path
                break
        if path is None:
            raise OSError("could not allocate a unique history id")

        document: dict[str, object] = {
            "version": 1,
            "id": history_id,
            "uploaded_at": utc_now_text(),
            "record_count": len(history),
            "history": history,
        }
        atomic_write_json(path, document)
        return document

    def load(self, history_id: str) -> dict[str, object]:
        """Load a stored document by id, validating its basic shape."""
        path = self._path_for(history_id)
        try:
            with path.open("r", encoding="utf-8") as file:
                document = json.load(file)
        except FileNotFoundError as exc:
            raise HistoryNotFoundError(
                f"No history with id {history_id!r}."
            ) from exc
        except json.JSONDecodeError as exc:
            raise OSError(f"stored history {history_id} is not valid JSON") from exc

        if not isinstance(document, dict):
            raise OSError(f"stored history {history_id} is not an object")
        if document.get("id") != history_id:
            raise OSError(f"stored history {history_id} has a mismatched id")
        if not isinstance(document.get("history"), list):
            raise OSError(f"stored history {history_id} has no history list")
        return document


class YearInMusicServer(ThreadingHTTPServer):
    """HTTP server carrying the store and the upload-size limit."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        store: HistoryStore,
        max_body_bytes: int,
    ) -> None:
        """Attach the store and upload limit, then bind the socket."""
        self.store = store
        self.max_body_bytes = max_body_bytes
        self.quiet = False
        super().__init__(server_address, handler_class)


class YearInMusicHandler(BaseHTTPRequestHandler):
    """Route requests and translate failures into clear HTTP responses."""

    server_version = "ArveniaYearInMusic/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ---------------------------------------------------------------- routing

    def do_GET(self) -> None:
        """Handle a GET request."""
        self._run(self._handle_get)

    def do_POST(self) -> None:
        """Handle a POST request."""
        self._run(self._handle_post)

    def do_PUT(self) -> None:
        """Reject PUT with 405 instead of the default 501."""
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        """Reject PATCH with 405 instead of the default 501."""
        self._method_not_allowed()

    def do_DELETE(self) -> None:
        """Reject DELETE with 405 instead of the default 501."""
        self._method_not_allowed()

    def do_HEAD(self) -> None:
        """Reject HEAD with 405 instead of the default 501."""
        self._method_not_allowed()

    def do_OPTIONS(self) -> None:
        """Reject OPTIONS with 405 instead of the default 501."""
        self._method_not_allowed()

    def _run(self, handler) -> None:
        """Call a route handler and turn exceptions into HTTP errors."""
        try:
            handler()
        except HttpError as exc:
            self._send_error(
                exc.status, exc.code, exc.message, exc.headers
            )
        except (BrokenPipeError, ConnectionResetError):
            # The client went away; there is nobody left to answer.
            self.close_connection = True
        except Exception:
            logging.exception(
                "Unhandled error while handling %s %s", self.command, self.path
            )
            try:
                self._send_error(
                    500,
                    "internal_error",
                    "The server hit an unexpected error.",
                )
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    def _handle_get(self) -> None:
        """Dispatch GET requests."""
        parsed = urlsplit(self.path)
        segments = [part for part in parsed.path.split("/") if part]

        if parsed.path in ("/", "/index.html"):
            self._send_html(
                200, render_home_page(datetime.now(timezone.utc).year)
            )
            return

        if segments == ["health"]:
            self._send_json(200, {"status": "ok"})
            return

        if not segments or segments[0] != "histories":
            raise HttpError(404, "not_found", "No such endpoint.")

        if len(segments) == 1:
            raise HttpError(
                405,
                "method_not_allowed",
                "Use POST /histories to upload a history.",
                {"Allow": "POST"},
            )

        history_id = segments[1]
        if not HISTORY_ID_PATTERN.fullmatch(history_id):
            raise HttpError(
                404, "history_not_found", "No history with that id."
            )

        if len(segments) == 2:
            document = self._load_document(history_id)
            self._send_json(200, self._metadata(document))
            return

        if len(segments) == 3 and segments[2] == "year":
            self._send_year(parsed.query, history_id, as_html=True)
            return

        if len(segments) == 3 and segments[2] == "year.json":
            self._send_year(parsed.query, history_id, as_html=False)
            return

        raise HttpError(404, "not_found", "No such endpoint.")

    def _handle_post(self) -> None:
        """Dispatch POST requests."""
        parsed = urlsplit(self.path)
        segments = [part for part in parsed.path.split("/") if part]

        if segments == ["histories"]:
            self._handle_upload()
            return

        # A known page or API path with the wrong method is a 405; a truly
        # unknown path is a 404.
        if (
            parsed.path in ("/", "/index.html")
            or segments == ["health"]
            or (segments and segments[0] == "histories")
        ):
            raise HttpError(
                405,
                "method_not_allowed",
                f"{self.command} is not allowed for this resource.",
                {"Allow": "GET"},
            )

        raise HttpError(404, "not_found", "No such endpoint.")

    def _method_not_allowed(self) -> None:
        """Answer an unsupported HTTP method with 405 and an Allow header."""
        self._send_error(
            405,
            "method_not_allowed",
            f"{self.command} is not supported by this service.",
            {"Allow": "GET, POST"},
        )

    # ---------------------------------------------------------------- upload

    def _handle_upload(self) -> None:
        """Validate and store one uploaded history."""
        history = self._read_json_body()
        try:
            parse_history(history)
        except ValueError as exc:
            raise HttpError(400, "invalid_history", str(exc)) from exc

        try:
            document = self.server.store.save(history)
        except OSError:
            logging.exception("Could not store uploaded history")
            raise HttpError(
                500,
                "storage_error",
                "The history could not be stored. Try again later.",
            )

        history_id = str(document["id"])
        payload = {
            "id": history_id,
            "uploaded_at": document["uploaded_at"],
            "record_count": document["record_count"],
            "metadata_url": f"/histories/{history_id}",
            "json_url": f"/histories/{history_id}/year.json",
            "html_url": f"/histories/{history_id}/year",
        }
        self._send_json(
            201, payload, {"Location": f"/histories/{history_id}"}
        )

    def _read_json_body(self) -> object:
        """Read and decode the JSON request body.

        The size is checked from ``Content-Length`` before reading, so an
        oversized body is not loaded into memory. Chunked requests are not
        supported and get a 411 response.
        """
        content_type = self.headers.get("Content-Type", "")
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            self.close_connection = True
            raise HttpError(
                415,
                "unsupported_media_type",
                "Send the history with Content-Type: application/json.",
            )

        length_text = self.headers.get("Content-Length")
        if length_text is None:
            self.close_connection = True
            raise HttpError(
                411,
                "length_required",
                "A Content-Length header is required.",
            )
        try:
            length = int(length_text)
        except ValueError as exc:
            self.close_connection = True
            raise HttpError(
                400,
                "invalid_content_length",
                "Content-Length must be a whole number.",
            ) from exc
        if length < 0:
            self.close_connection = True
            raise HttpError(
                400,
                "invalid_content_length",
                "Content-Length cannot be negative.",
            )
        if length > self.server.max_body_bytes:
            self.close_connection = True
            raise HttpError(
                413,
                "payload_too_large",
                f"The body is larger than the {self.server.max_body_bytes} "
                f"byte limit.",
            )

        raw_body = self.rfile.read(length)
        if len(raw_body) != length:
            self.close_connection = True
            raise HttpError(
                400, "incomplete_body", "The request body ended early."
            )

        try:
            text = raw_body.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HttpError(
                400, "invalid_encoding", "The body must be UTF-8 JSON."
            ) from exc

        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise HttpError(
                400,
                "invalid_json",
                f"Body is not valid JSON: {exc.msg} at line "
                f"{exc.lineno}, column {exc.colno}.",
            ) from exc

    # --------------------------------------------------------------- reading

    def _load_document(self, history_id: str) -> dict[str, object]:
        """Load a document or raise the appropriate HTTP error."""
        try:
            return self.server.store.load(history_id)
        except HistoryNotFoundError as exc:
            raise HttpError(404, "history_not_found", str(exc)) from exc
        except OSError:
            logging.exception("Could not read history %s", history_id)
            raise HttpError(
                500,
                "storage_error",
                "The stored history could not be read.",
            )

    def _metadata(self, document: dict[str, object]) -> dict[str, object]:
        """Build the public metadata response for a stored history."""
        history_id = str(document["id"])
        history = document["history"]
        return {
            "id": history_id,
            "uploaded_at": document["uploaded_at"],
            "record_count": len(history),
            "json_url": f"/histories/{history_id}/year.json",
            "html_url": f"/histories/{history_id}/year",
        }

    def _send_year(
        self, query: str, history_id: str, as_html: bool
    ) -> None:
        """Validate the year/top query and send the requested summary."""
        params = parse_qs(query, keep_blank_values=True)
        year = self._year_parameter(params)
        top = self._top_parameter(params)

        document = self._load_document(history_id)
        try:
            plays = parse_history(document["history"])
        except ValueError:
            logging.exception("Stored history %s became invalid", history_id)
            raise HttpError(
                500,
                "stored_history_invalid",
                "The stored history is not valid.",
            )

        summary = build_year_summary(plays, year, top)
        if as_html:
            self._send_html(200, render_year_page(summary))
        else:
            self._send_json(200, summary)

    @staticmethod
    def _year_parameter(params: dict[str, list[str]]) -> int:
        """Read the required ``year`` query parameter."""
        values = params.get("year")
        if values is None or values == [""]:
            raise HttpError(
                400,
                "missing_year",
                "Query parameter 'year' is required, for example ?year=2026.",
            )
        if len(values) > 1:
            raise HttpError(
                400,
                "duplicate_parameter",
                "Query parameter 'year' may only be given once.",
            )
        try:
            year = int(values[0])
        except ValueError as exc:
            raise HttpError(
                400,
                "invalid_year",
                "Query parameter 'year' must be a whole number.",
            ) from exc
        if not 1 <= year <= 9999:
            raise HttpError(
                400,
                "invalid_year",
                "Query parameter 'year' must be between 1 and 9999.",
            )
        return year

    @staticmethod
    def _top_parameter(params: dict[str, list[str]]) -> int:
        """Read the optional ``top`` query parameter."""
        values = params.get("top")
        if values is None:
            return DEFAULT_TOP
        if values == [""]:
            raise HttpError(
                400,
                "invalid_top",
                "Query parameter 'top' must be a whole number.",
            )
        if len(values) > 1:
            raise HttpError(
                400,
                "duplicate_parameter",
                "Query parameter 'top' may only be given once.",
            )
        try:
            top = int(values[0])
        except ValueError as exc:
            raise HttpError(
                400,
                "invalid_top",
                "Query parameter 'top' must be a whole number.",
            ) from exc
        if top < 0:
            raise HttpError(
                400, "invalid_top", "Query parameter 'top' cannot be negative."
            )
        return top

    # -------------------------------------------------------------- responses

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Send one complete response with a correct Content-Length."""
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _send_json(
        self,
        status: int,
        payload: object,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Send a JSON response using the service's common headers."""
        body = json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        merged = dict(JSON_SECURITY_HEADERS)
        merged.update(headers or {})
        self._send(status, body, "application/json; charset=utf-8", merged)

    def _send_html(
        self, status: int, document: str, headers: dict[str, str] | None = None
    ) -> None:
        """Send an HTML response with a restrictive content policy."""
        merged = dict(HTML_SECURITY_HEADERS)
        merged.update(headers or {})
        self._send(
            status,
            document.encode("utf-8"),
            "text/html; charset=utf-8",
            merged,
        )

    def _send_error(
        self,
        status: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Send a consistent JSON error body."""
        payload = {
            "error": {
                "status": status,
                "code": code,
                "message": message,
            }
        }
        self._send_json(status, payload, headers)

    def log_message(self, format: str, *args: object) -> None:
        """Log requests unless the server was started in quiet test mode."""
        if getattr(self.server, "quiet", False):
            return
        super().log_message(format, *args)


def create_server(
    host: str,
    port: int,
    data_dir: str | Path,
    max_body_bytes: int = DEFAULT_MAX_UPLOAD_MB * 1024 * 1024,
    quiet: bool = False,
) -> YearInMusicServer:
    """Create a configured server; useful for tests as well as ``main``."""
    store = HistoryStore(data_dir)
    server = YearInMusicServer(
        (host, port), YearInMusicHandler, store, max_body_bytes
    )
    server.quiet = quiet
    return server


def positive_int(text: str) -> int:
    """Argparse type for a positive integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a whole number") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return value


def port_argument(text: str) -> int:
    """Argparse type for a TCP port number."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be a whole number") from exc
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return value


def main(argv: list[str] | None = None) -> int:
    """Run the service until interrupted."""
    parser = argparse.ArgumentParser(
        description="Serve year-in-music summaries over HTTP."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="address to bind (default: 127.0.0.1; use 0.0.0.0 in Docker)",
    )
    parser.add_argument(
        "--port",
        type=port_argument,
        default=DEFAULT_PORT,
        help=f"TCP port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().with_name("data"),
        help="where uploaded histories are stored (default: ./data)",
    )
    parser.add_argument(
        "--max-upload-mb",
        type=positive_int,
        default=DEFAULT_MAX_UPLOAD_MB,
        help=f"upload limit in MB (default: {DEFAULT_MAX_UPLOAD_MB})",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        server = create_server(
            args.host,
            args.port,
            args.data_dir,
            args.max_upload_mb * 1024 * 1024,
        )
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    host, port = server.server_address[:2]
    print(f"Year in Music listening on http://{host}:{port}")
    print(f"Storing uploaded histories in {server.store.data_dir}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
