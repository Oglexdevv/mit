# Task 4 — My year as a service

## The problem in my words

I have to turn the task 3 calculation into a web service. A person uploads a
listening history, gets an id for it, and can later ask for the same year in
music as JSON or as an HTML page. The service has to validate bad requests,
answer with suitable HTTP status codes, and keep the uploaded histories on disk
so they are still there after a restart.

I used only the Python standard library: `http.server` for the server,
`json` for the data and API, and inline CSS/JavaScript for the page. There is
nothing to install.

## How to start it

From this folder:

```bash
cd task4
python task4.py
```

It listens on **http://127.0.0.1:8000**. Uploaded histories are stored in
`task4/data/` by default.

Options:

```bash
python task4.py --host 0.0.0.0 --port 8000 --data-dir data --max-upload-mb 50
```

- `--host` defaults to `127.0.0.1`. Use `0.0.0.0` if the service must be
  reachable from outside the machine (for example in Docker).
- `--port` defaults to `8000`.
- `--data-dir` defaults to `data/` next to `task4.py`.
- `--max-upload-mb` defaults to 50 MB. The real `history.json` is 6.3 MB.

If port 8000 is already occupied, choose another port, for example
`--port 8123`; every URL below just changes the port. I tested the real file on
port 8123 for that reason, but the default remains 8000 as `TASK.md` asks.

Open `http://127.0.0.1:8000/` in a browser for the upload page. It reads the
chosen file, sends its raw JSON to `POST /histories`, and redirects to the HTML
summary.

## How to run the tests

```bash
cd task4
python -m unittest -v test_task4.py
```

There are 43 tests. They start the real threaded server on an ephemeral port,
use temporary data directories, and call the endpoints with `urllib`. They
cover uploads, the exact JSON shape, the HTML page, HTML escaping, Unicode,
every error path, oversized bodies, a missing `Content-Length`, corrupt stored
files, and a real stop/start with the same data directory.

One extra test uploads the real 6.3 MB `../task3/history.json` and checks the
2026 result end to end. If you copy `task4/` somewhere without `task3/`, that
single test is skipped instead of failing, so the folder still works on its
own.

## Endpoints

All request and response bodies are UTF-8.

### `GET /`

Returns the upload page (`200`, `text/html`). The page contains a form, a short
explanation, and a `curl` example. It uses one small inline script to upload
the file; the API itself does not require JavaScript.

```bash
curl http://localhost:8000/
```

### `GET /health`

Returns `200` with:

```json
{"status": "ok"}
```

```bash
curl http://localhost:8000/health
```

### `POST /histories`

Stores a history. The body must be the raw JSON list, with
`Content-Type: application/json`. `application/json; charset=utf-8` is also
accepted, and a UTF-8 BOM is tolerated.

Success is `201 Created`:

```json
{
  "id": "65a1924557be5de99867dd8adac66e28",
  "uploaded_at": "2026-11-30T15:40:12Z",
  "record_count": 14772,
  "metadata_url": "/histories/65a1924557be5de99867dd8adac66e28",
  "json_url": "/histories/65a1924557be5de99867dd8adac66e28/year.json",
  "html_url": "/histories/65a1924557be5de99867dd8adac66e28/year"
}
```

The response also has a `Location: /histories/{id}` header. The id is 32
lowercase hexadecimal characters from `secrets.token_hex(16)`; it is
unguessable and is the only key needed to read the history back.

```bash
curl -X POST http://localhost:8000/histories \
  -H "Content-Type: application/json" \
  --data-binary @history.json
```

Errors:

| Status | Code | When |
| --- | --- | --- |
| 400 | `invalid_json` | The body is not valid JSON. |
| 400 | `invalid_encoding` | The body is not UTF-8. |
| 400 | `invalid_content_length` | `Content-Length` is not a non-negative integer. |
| 400 | `incomplete_body` | The connection ended before the declared body length. |
| 400 | `invalid_history` | The JSON is not a list, or a record is malformed. The message names the record. |
| 411 | `length_required` | There is no `Content-Length` (chunked uploads are not supported). |
| 413 | `payload_too_large` | The body exceeds `--max-upload-mb`. |
| 415 | `unsupported_media_type` | `Content-Type` is not `application/json`. |
| 500 | `storage_error` | The server could not write the history to disk. |

### `GET /histories/{id}`

Returns metadata, not the raw history:

```json
{
  "id": "65a1924557be5de99867dd8adac66e28",
  "uploaded_at": "2026-11-30T15:40:12Z",
  "record_count": 14772,
  "json_url": "/histories/65a1924557be5de99867dd8adac66e28/year.json",
  "html_url": "/histories/65a1924557be5de99867dd8adac66e28/year"
}
```

```bash
curl http://localhost:8000/histories/65a1924557be5de99867dd8adac66e28
```

`404 history_not_found` if the id is unknown or not the expected 32-hex form.

### `GET /histories/{id}/year.json?year=YYYY&top=N`

Returns the same JSON object as task 3 (`year`, `minutes`, `top_artists`,
`top_tracks`, `minutes_by_month`), with the same counting rules: no podcasts, no
plays under 30,000 ms, all milliseconds summed before rounding down.

- `year` is required and must be an integer from 1 to 9999.
- `top` is optional, defaults to 5, and must be zero or greater. Zero gives
  empty `top_artists` and `top_tracks` lists.
- Unknown query parameters are ignored.

```bash
curl "http://localhost:8000/histories/ID/year.json?year=2026&top=5"
```

Example with the real file:

```json
{
  "year": 2026,
  "minutes": 41330,
  "top_artists": [
    {"name": "The Copper Foxes", "minutes": 4208},
    {"name": "Selene Oaks", "minutes": 2738}
  ],
  "top_tracks": [
    {"name": "Cold Coffee", "artist": "The Copper Foxes", "plays": 296}
  ],
  "minutes_by_month": {"01": 3498, "02": 2785}
}
```

The real response contains all twelve months and the requested number of
artists and tracks.

Errors:

| Status | Code | When |
| --- | --- | --- |
| 400 | `missing_year` | `year` is absent or blank. |
| 400 | `invalid_year` | `year` is not an integer from 1 to 9999. |
| 400 | `invalid_top` | `top` is not a non-negative integer. |
| 400 | `duplicate_parameter` | `year` or `top` is given more than once. |
| 404 | `history_not_found` | No history has that id. |
| 500 | `stored_history_invalid` | The stored file was damaged or edited into invalid records. |
| 500 | `storage_error` | The stored file could not be read. |

### `GET /histories/{id}/year?year=YYYY&top=N`

The same parameters and errors as the JSON endpoint, but the response is a
self-contained HTML page (`200`, `text/html`) with the total minutes, the top
artists and their bars, the top tracks and the twelve-month chart. It has no
external images, fonts, or scripts and works offline.

```bash
curl "http://localhost:8000/histories/ID/year?year=2026&top=5" > year.html
```

### Wrong methods and unknown paths

A known path with an unsupported method returns `405 method_not_allowed` and an
`Allow` header. `PUT`, `PATCH`, `DELETE`, `HEAD` and `OPTIONS` are rejected this
way. An unknown path returns `404 not_found`.

Every error uses the same envelope:

```json
{
  "error": {
    "status": 400,
    "code": "missing_year",
    "message": "Query parameter 'year' is required, for example ?year=2026."
  }
}
```

## How the data is stored, and why it survives a restart

Each upload becomes one file, `data/{id}.json`, containing:

```json
{
  "version": 1,
  "id": "...",
  "uploaded_at": "2026-11-30T15:40:12Z",
  "record_count": 14772,
  "history": [ ... the uploaded records ... ]
}
```

The entire validated history is stored, not a precomputed summary, so the same
upload can answer for different years and different `top` values. On startup
the service only needs the data directory; there is no in-memory index that
would be lost. A request for `/histories/{id}/...` opens
`data/{id}.json` directly.

To avoid a half-written file, `atomic_write_json` writes to a temporary file in
the same directory, flushes it, calls `os.fsync`, and then uses `os.replace` to
move it over the destination. A reader sees either the complete old file or the
complete new file. All JSON is read and written as UTF-8.

The id is checked against `^[0-9a-f]{32}$` before it becomes a path, so a value
like `../../secrets` cannot escape the data directory.

## Design decisions and why

- **Standard library only.** `ThreadingHTTPServer` is enough for this workload,
  needs no installation, and makes the whole service easy to run and inspect.
  A framework would shorten the routing code, but would add a dependency for a
  small API.
- **Separate core, page and server.** `yearinmusic.py` contains the task 3
  rules, `webpage.py` contains the HTML strings, and `task4.py` contains HTTP,
  storage and routing. The JSON and HTML endpoints therefore produce the same
  numbers, and I can test the calculation without a socket.
- **Task 3 rules are copied, not imported from `../task3`.** Each task folder
  can be submitted and run on its own. The duplication is limited to the
  parsing and aggregation functions, which are tested directly.
- **Validate before storing.** The whole upload is parsed with
  `parse_history` before anything is written. A malformed history never gets an
  id, so a later summary cannot fail because of an earlier bad upload.
- **Random ids, no listing endpoint.** There is no account system. The id is a
  capability: anyone who has it can read that history. I deliberately do not
  expose a list of all ids.
- **Strict timestamp format.** `YYYY-MM-DDTHH:MM:SSZ` is the format in
  `TASK.md`. A different format is rejected instead of guessing whether an
  offset should be converted.
- **HTML escaping and a Content Security Policy.** Track and artist names are
  user data. They are escaped with `html.escape`, and the page sends a
  restrictive CSP, `X-Frame-Options: DENY` and `Cache-Control: no-store`.
- **Bounded uploads.** `Content-Length` is checked before reading, so a huge
  upload is rejected with 413 without loading it into memory. Chunked requests
  are not supported and get 411; this is documented.
- **Consistent errors.** Every failure is JSON with a status, a machine-readable
  code and a human message, even for an HTML page request. That makes `curl`
  and client code easier to write.

## Assumptions

- The task 3 counting rules are unchanged: podcasts are records with both
  metadata names `null`; short plays are `< 30,000` ms; skipped plays still
  count; the timestamp's date is the play date.
- A history must be a JSON list. An empty list is accepted and produces a
  zero summary.
- The service accepts only raw JSON bodies, not `multipart/form-data`. The
  browser page reads the file with JavaScript and sends the raw JSON, and the
  `curl` examples do the same.
- `top` has no upper bound, but the response can never contain more artists or
  tracks than the data has. A huge `top` therefore does not allocate a huge
  list.
- Histories are stored unencrypted on the local disk. The service is intended
  for a trusted machine or a private deployment, not as a public multi-tenant
  product.
- There is no deletion, expiry or account ownership. See the limitations.

## Edge cases covered by tests

- A hand-computed history with a short play, a podcast, a 2025 play, a December
  30,000 ms play (0 minutes for that month), and a tie between two tracks.
- Empty history; a year with no plays; `top=0`; `top=1`.
- Missing, blank, non-numeric, out-of-range and duplicate `year`.
- Negative and non-numeric `top`.
- Invalid JSON, a JSON object instead of a list, and a bad record.
- Wrong content type, oversized body, and a raw request with no
  `Content-Length`.
- Unknown id, malformed id, unknown path, GET on `/histories`, POST on the year
  page, and PUT.
- A corrupt stored file and a valid stored file containing an invalid record
  (both become 500, not a crash).
- HTML escaping of `<script>` and `&`, Unicode in JSON and HTML.
- A real restart against the same data directory: the same id still returns the
  same summary.
- The real 6.3 MB history: 201 with 14,772 records, 41,330 minutes, the exact
  Copper Foxes/Cold Coffee result, twelve month values, and the HTML page.

## Complexity

An upload with `n` records takes `O(n)` time to validate and `O(size)` time to
write; the JSON body and parsed list are held in memory, so memory is `O(size +
n)`. A summary is `O(n)` to filter and aggregate, plus `O(a log a + t log t)`
to sort artists and tracks. Storage grows linearly with the number and size of
uploads. There is no database and no index, so reading one history is a single
file open.

## Limitations and future improvements

- No authentication, deletion, expiry or ownership. Anyone with an id can read
  that history forever. A real service would add accounts, signed links,
  expiration and a delete endpoint.
- No TLS. A deployment would put this behind a reverse proxy such as Caddy or
  nginx.
- No rate limiting, request timeout or per-user quota. The upload size limit is
  the only resource guard.
- The whole upload is parsed and kept in memory. Streaming a very large JSON
  array would need a different parser.
- Only one process should write to a data directory. The atomic replace makes
  individual writes safe, but there is no coordination between several service
  instances.
- The HTML page is a summary, not a full social sharing product: no images, no
  download-as-image, no custom themes.
- The browser upload uses JavaScript. A no-JavaScript form would need
  `multipart/form-data` parsing, which I left out to keep the API and the
  dependencies simple.
- If a stored file is deleted manually, the service returns 404; there is no
  backup or repair command.
