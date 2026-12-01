# Explanation — Task 4, line by line

Task 4 turns the calculation from task 3 into a small web service. This is the
teaching document for it: the contract, the architecture, every function, the
HTTP details, a tiny end-to-end trace, the tests, the vocabulary, the design
trade-offs, and five interview questions.

---

## 1. What the task asks

The service must:

1. Accept a listening history like task 3's `history.json` and store it.
2. Give each upload a way to be found later, for example an id.
3. Answer with the same JSON summary as task 3 for a chosen year, with a
   configurable number of artists and tracks (5 by default).
4. Answer with an HTML page that shows at least the minutes, the top artists
   and the top tracks.
5. Return a clear error and a fitting HTTP status for bad requests instead of
   crashing.
6. Keep the histories on disk so they survive a stop and a restart.
7. Listen on port 8000. The endpoints are my design.

I kept the task 3 counting rules exactly:

- a play counts only if its timestamp is in the requested year;
- podcasts do not count;
- `ms_played < 30_000` does not count, exactly `30_000` does;
- `skipped` is not a filter;
- milliseconds are summed first, then each displayed figure is floored by
  `60_000`;
- artists are ranked by raw milliseconds;
- tracks are ranked by number of counted plays, identified by
  `(track name, artist)`.

### The endpoints I designed

| Method | Path | What it does | Success |
| --- | --- | --- | --- |
| `GET` | `/` | Upload page | `200` HTML |
| `GET` | `/health` | Liveness check | `200` `{"status":"ok"}` |
| `POST` | `/histories` | Validate and store a history | `201` JSON with the new id |
| `GET` | `/histories/{id}` | Metadata for one stored history | `200` JSON |
| `GET` | `/histories/{id}/year.json?year=YYYY&top=N` | Task 3 JSON summary | `200` JSON |
| `GET` | `/histories/{id}/year?year=YYYY&top=N` | Shareable HTML summary | `200` HTML |

The JSON and HTML endpoints call the same aggregation function, so they cannot
disagree about the numbers.

---

## 2. The files

| File | What it is | Why it exists |
| --- | --- | --- |
| `TASK.md` | The original problem | I did not modify it. |
| `task4.py` | HTTP server, routing, storage and CLI | The service itself. |
| `yearinmusic.py` | Parsing and aggregation, copied from task 3 | Keeps the counting rules separate from HTTP and makes them directly testable. |
| `webpage.py` | The two HTML documents, CSS and the upload script | Keeps a very large amount of presentation out of the routing code. |
| `test_task4.py` | 43 tests | Core logic, real HTTP calls, errors, persistence and the real file. |
| `README.md` | How to run and use the service | Written in first person, with every endpoint and error. |
| `.gitignore` | Ignores `data/` and Python caches | Uploaded histories are user data, not source code. |
| `EXPLANATION_task4.md` | This document | Learning material. |

The separation is deliberate:

```text
task4.py        HTTP, validation of request framing, storage, routing
    │
    ├── yearinmusic.py   what counts as a play, how totals are built
    └── webpage.py       how a summary becomes HTML
```

I copied the task 3 logic instead of importing `../task3/task3.py`. Each task
folder should be runnable on its own. The duplication is limited to the parser
and the aggregation, and those functions are tested directly here.

---

## 3. The request lifecycle

### Upload

```text
client
  │  POST /histories  (raw JSON body)
  ▼
handler
  │  check Content-Type, Content-Length, size limit
  │  decode UTF-8, json.loads
  │  parse_history: validate every record
  ▼
HistoryStore.save
  │  random 32-hex id
  │  write data/{id}.json atomically
  ▼
201 + id + links
```

### Reading a summary

```text
client
  │  GET /histories/{id}/year.json?year=2026&top=5
  ▼
handler
  │  validate id shape and query parameters
  │  read data/{id}.json
  │  parse_history: validate the stored records again
  │  build_year_summary
  ▼
200 + JSON   or   200 + HTML
```

The service has no database. One upload is one file. That is enough for this
task and makes persistence easy to see and test.

---

## 4. `yearinmusic.py`, function by function

This module is a self-contained copy of the task 3 core. I will explain the
reasoning again because the web service depends on exactly these rules.

### Module header and constants (lines 1–17)

```python
MS_PER_MINUTE = 60_000
MIN_PLAY_MS = 30_000
DEFAULT_TOP = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
```

| Line | Plain English | Why it is there / what breaks without it |
| --- | --- | --- |
| Module docstring | Says this is the core, separate from HTTP. | A reader knows why the file exists and that the service and HTML share it. |
| `from __future__ import annotations` | Defers annotation evaluation. | Keeps annotations as strings and avoids importing typing names only for annotations. |
| `from dataclasses import dataclass` | Generates the small `Play` class methods. | Without it I would write `__init__`, `__repr__` and equality by hand. |
| `from datetime import datetime` | Parses timestamps. | Needed for strict date validation. |
| `MS_PER_MINUTE = 60_000` | One minute in milliseconds. | A named constant documents the unit; a wrong literal would silently change every number. |
| `MIN_PLAY_MS = 30_000` | The inclusive threshold. | The task says below 30 seconds does not count. The name makes the boundary explicit. |
| `DEFAULT_TOP = 5` | The default number of artists and tracks. | Task 4 says 5 if not chosen. |
| `TIMESTAMP_FORMAT` | The exact expected timestamp shape. | Error messages and parsing stay consistent. |

### `Play` (lines 20–32)

```python
@dataclass(frozen=True)
class Play:
    played_at: datetime
    ms_played: int
    track: str | None
    artist: str | None

    @property
    def is_music(self) -> bool:
        return self.track is not None
```

| Part | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `@dataclass(frozen=True)` | A small immutable value object. | Immutability means a validated play cannot be changed by later code. Without the decorator I would repeat boilerplate. |
| `played_at`, `ms_played` | When the play happened and how long it lasted. | These are the only fields the aggregation needs beyond names. |
| `track`, `artist` | A name, or `None` for a podcast. | The `None` case is how podcasts are represented. |
| `is_music` | Music means a track name exists. | Keeps the podcast decision in one place. The parser guarantees both names are present or both are absent. |
| No `episode_name` field | Podcasts are excluded entirely. | Keeping the episode name would not change any summary number. |

### `parse_timestamp` (lines 35–48)

```python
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
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `isinstance(value, str)` | `ts` must be text. | Without it `strptime` would raise `TypeError`, which is less clear and does not name the record. |
| `strptime` | Parses and checks a real calendar date and time. | A regex would accept impossible dates such as `2026-02-31`. `strptime` rejects them. |
| `record_number` in the message | The error identifies which JSON element is bad. | A user with 15,000 records needs to find the row quickly. |
| `from exc` | Preserves the original parse error as the cause. | Good for debugging while keeping the public message concise. |
| No timezone conversion | The date written in the string is the play date. | The task format ends in `Z` and the date at the start determines the year. Converting could move a play across a year or month boundary. |

### `is_non_empty_string` (lines 51–53)

```python
return isinstance(value, str) and bool(value.strip())
```

This is true only for a string with at least one non-space character. It
rejects `""` and `"   "`, but it does **not** modify the stored name. The
original spelling is preserved for output. Using one helper for track and
artist keeps the rule consistent.

### `parse_record` (lines 56–94)

```python
if not isinstance(record, dict):
    raise ValueError(...)

timestamp = parse_timestamp(record.get("ts"), record_number)

ms_played = record.get("ms_played")
if isinstance(ms_played, bool) or not isinstance(ms_played, int):
    raise ValueError(...)
if ms_played < 0:
    raise ValueError(...)

track = record.get("master_metadata_track_name")
artist = record.get("master_metadata_album_artist_name")

if track is None and artist is None:
    return Play(timestamp, ms_played, None, None)

if is_non_empty_string(track) and is_non_empty_string(artist):
    return Play(timestamp, ms_played, track, artist)

raise ValueError(...)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Dict check | Each element must be a JSON object. | Otherwise a string or list element would fail later with a confusing `AttributeError`. |
| `record.get("ts")` | Missing becomes `None`, which the timestamp parser rejects with the record number. | `record["ts"]` would raise `KeyError` without a useful record number. |
| Bool check before int check | In Python, `bool` is a subclass of `int`; `True` would otherwise pass as 1 ms. | A boolean is not a duration. Rejecting it avoids a silent wrong total. |
| Negative check | A play cannot have a negative duration. | A negative value would reduce totals. |
| `.get` for both names | Missing names become `None`. | This is how a podcast is represented. |
| Both `None` → podcast | Returns a `Play` with no names. | Valid podcasts are accepted during validation and excluded later by `is_music`. |
| Both non-empty strings → music | Returns a normal play. | The real music records have both names. |
| Final `raise` | Catches one missing name, a wrong type, or an empty name. | A half-formed record is malformed, not half a song. |

**Important:** `skipped` is deliberately not checked. Task 4 references task 3's
rules, and task 3 says only podcasts and short plays are excluded. A long play
with `"skipped": true` still counts. This is not a rare corner: the provided
file has 2,542 records with `"skipped": true`.

### `parse_history` (lines 97–111)

```python
if not isinstance(records, list):
    raise ValueError(
        f"history must be a JSON list of records, "
        f"got {type(records).__name__}"
    )
return [
    parse_record(record, record_number)
    for record_number, record in enumerate(records, start=1)
]
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Top-level list check | The upload must be a JSON array. | An object would otherwise be iterated as keys, producing nonsense. |
| 1-based `enumerate` | Record numbers match how a human counts. | The first bad record should be "record 1", not "record 0". |
| List comprehension | Validates every record and returns `Play` objects. | A later request never has to deal with raw JSON shapes. |
| Eager validation | Every record is checked, including other years. | A broken 2027 record should not be hidden just because I asked for 2026. |

The service calls `parse_history` twice: once before saving, so a bad upload is
never stored, and once when reading, so a file edited on disk cannot produce a
crash or a misleading summary.

### `build_year_summary` (lines 114–178)

Signature:

```python
def build_year_summary(
    plays: list[Play], year: int, top: int = DEFAULT_TOP
) -> dict[str, object]:
```

```python
if top < 0:
    raise ValueError("top cannot be negative")
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Negative check | A negative number of artists is meaningless. | Python's negative slicing means "all but the last N", which is not what a caller expects. |

```python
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
    ...
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `total_ms` | Grand total in milliseconds. | Avoids a second pass later. |
| `artist_ms` | Artist → milliseconds. | Artist minutes must come from that artist's own raw total. |
| `track_plays` | `(track, artist)` → count. | A song title alone can belong to several artists; the pair is the identity. |
| `month_ms` | Twelve buckets, index 0 = January. | A missing month stays 0 instead of disappearing from the output. |
| `year` filter | Keeps only the requested calendar year. | The file contains 2025, 2026 and 2027 plays. |
| `is_music` | Drops podcasts. | A podcast can be hours long and would distort everything. |
| `>= MIN_PLAY_MS` | 30,000 counts; 29,999 does not. | The task's boundary is inclusive. Using `>` would drop exactly 30-second plays. |
| `continue` | Skips the record without special cases below. | Keeps the accumulation block flat and readable. |

```python
assert play.track is not None and play.artist is not None
total_ms += play.ms_played

artist_ms[play.artist] = artist_ms.get(play.artist, 0) + play.ms_played

track_key = (play.track, play.artist)
track_plays[track_key] = track_plays.get(track_key, 0) + 1

month_ms[play.played_at.month - 1] += play.ms_played
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `assert` | Documents that a music play has both names. | `parse_record` already guaranteed it. The assert is an internal sanity check, not input validation. Python's `-O` removes it, but the rest of the code still works because `is_music` implies a track. |
| `total_ms += ...` | Adds raw milliseconds. | This is the core of the rounding rule. Adding minutes here would lose time repeatedly. |
| Artist update | New artists start at 0. | Without the default, the first play of every artist raises `KeyError`. |
| Track count | Counts plays, not milliseconds. | Task 3 ranks tracks by number of plays, unlike artists. |
| `month - 1` | Converts 1-based months to the list's 0-based indexes. | January is index 0 and December is index 11. |

```python
artist_rows = sorted(
    artist_ms.items(), key=lambda item: (-item[1], item[0])
)[:top]
top_artists = [
    {"name": name, "minutes": milliseconds // MS_PER_MINUTE}
    for name, milliseconds in artist_rows
]
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Artist sort key | Milliseconds descending, then name ascending. | `reverse=True` alone would make ties descending by name. The tuple keeps the two rules independent. |
| `[:top]` | Keeps the requested count. | `top=0` gives an empty list; a huge `top` simply returns all available artists. |
| Floor each artist | Division happens after ranking. | If I floored first, two artists with 119,000 ms and 61,000 ms would both look like 1 minute and the wrong one could win a tie. |

```python
track_rows = sorted(
    track_plays.items(),
    key=lambda item: (-item[1], item[0][0], item[0][1]),
)[:top]
top_tracks = [
    {"name": track, "artist": artist, "plays": plays_count}
    for (track, artist), plays_count in track_rows
]
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Track sort key | Play count descending, then track name, then artist. | Two different artists can have the same title, so the artist is the final deterministic discriminator. |
| Output keys | Exactly the task 3 shape: `name`, `artist`, `plays`. | Extra keys would change the JSON contract. |

```python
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
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `f"{month:02d}"` | Produces `"01"` … `"12"`. | The required keys are zero-padded strings. |
| `range(1, 13)` | Emits all twelve months. | A month with no counted plays must still appear with 0. |
| Floor each month | Each month is rounded from its own milliseconds. | This is why the monthly values can add to less than the total. |
| Return dictionary | The exact JSON-ready structure. | `json.dumps` can serialize it directly. |

**Why the task 3 and task 4 implementations differ slightly:** task 3 first
builds a `counted` list, then loops over it; this version filters inside the
loop. The results are identical, and this version avoids an extra list of up to
15,000 objects per request. The trade-off is that the filter condition is in the
loop instead of a separate named list.

---

## 5. `task4.py`, function by function

### Module header, imports and constants (lines 1–56)

```python
DEFAULT_PORT = 8000
DEFAULT_MAX_UPLOAD_MB = 50
HISTORY_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
```

| Item | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Module docstring | Lists the endpoints and says data survives a restart. | It is the quickest orientation for a reader. |
| `argparse` | CLI options. | Without it the service would have no `--port`, `--data-dir` or `--help`. |
| `json` | Reads and writes JSON. | The history, API and stored files are JSON. |
| `logging` | Logs request problems. | An unexpected error should leave a server-side traceback without leaking it to the client. |
| `os`, `secrets`, `tempfile` | Atomic writing, random ids, temporary files. | These are the storage and id tools. |
| `datetime`, `timezone` | UTC upload time and default year. | `uploaded_at` and the upload form's year both need the current UTC year/time. |
| `ThreadingHTTPServer`, `BaseHTTPRequestHandler` | The HTTP server and request handler. | Standard library, no install. |
| `Path` | File paths. | Data-directory work is clearer with paths than strings. |
| `parse_qs`, `urlsplit` | Query and path parsing. | I need the path and the `year`/`top` parameters separately. |
| `render_home_page`, `render_year_page` | HTML rendering. | Keeps presentation in `webpage.py`. |
| `DEFAULT_TOP`, `build_year_summary`, `parse_history` | Core logic. | One source of truth for numbers and validation. |
| `DEFAULT_PORT = 8000` | The required port. | The task says port 8000. |
| `DEFAULT_MAX_UPLOAD_MB = 50` | A resource guard. | The real history is 6.3 MB; 50 MB allows normal files while rejecting runaway uploads. |
| `HISTORY_ID_PATTERN` | Exactly 32 lowercase hex characters. | This is both an id format and a path-traversal boundary. |
| `HTML_SECURITY_HEADERS` | CSP and frame protection. | The pages are HTML and include user-controlled names. |
| `JSON_SECURITY_HEADERS` | `nosniff` and no referrer. | Reduces browser guessing and referrer leakage. |

### `HistoryNotFoundError` and `HttpError` (lines 59–78)

```python
class HistoryNotFoundError(Exception):
    """Raised when a history id has no stored file."""


class HttpError(Exception):
    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}
```

| Part | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `HistoryNotFoundError` | A storage-layer "not found". | It lets `load` report a missing file without knowing about HTTP. |
| `HttpError` | A deliberate client-facing failure. | A route can raise one and the top-level `_run` turns it into a consistent response. |
| `status` | The HTTP status code. | The route chooses 400, 404, 405, etc. |
| `code` | A stable machine-readable label. | Clients can branch on `missing_year` without parsing English. |
| `message` | A human explanation. | The README examples and `curl` output are useful. |
| `headers` | Extra response headers such as `Allow`. | 405 responses need to say which methods are allowed. |

### `atomic_write_json` (lines 81–119)

```python
descriptor, temporary_name = tempfile.mkstemp(
    dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
)
temporary_path = Path(temporary_name)
with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
    descriptor = None
    json.dump(value, file, ensure_ascii=False, separators=(",", ":"))
    file.flush()
    os.fsync(file.fileno())
os.replace(temporary_path, path)
temporary_path = None
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `mkstemp(dir=path.parent)` | Creates a uniquely named temporary file beside the destination. | Same directory means `os.replace` is a same-filesystem rename, which is atomic on the platforms this runs on. A temp file in another directory could require a copy. |
| `prefix` / `suffix` | Makes leftovers recognizable and hidden. | Debugging is easier; a failed cleanup does not look like a real history. |
| `os.fdopen(..., encoding="utf-8")` | Owns the descriptor and writes UTF-8. | Unicode names must round-trip exactly. |
| `descriptor = None` | The file object now owns the descriptor. | The `finally` block will not close it twice. |
| `json.dump(...)` | Serializes the document. | `ensure_ascii=False` keeps names readable; compact separators keep files smaller. |
| `file.flush()` | Pushes Python's buffer to the OS. | `fsync` only synchronizes data that has reached the OS file descriptor. |
| `os.fsync` | Asks the OS to flush to durable storage. | A crash immediately after the response is less likely to lose the file. It is not a full database guarantee, but it is a reasonable local-file guarantee. |
| `os.replace` | Atomically renames the temp file over the destination. | A reader sees either the complete old file or the complete new file, never a half-written new one. |
| `temporary_path = None` | Marks the rename as done. | The cleanup block must not delete the real file. |
| `finally` | Closes the descriptor or deletes the temp file on failure. | A failed upload should not leave a Python handle or a hidden half-file behind. |

One subtlety: `os.replace` is atomic for a reader on the same filesystem, but
this is not a transaction across several files. I only ever write one file per
upload, so that limitation does not matter here.

### `utc_now_text` (lines 122–128)

```python
return (
    datetime.now(timezone.utc)
    .isoformat(timespec="seconds")
    .replace("+00:00", "Z")
)
```

This produces a timestamp such as `2026-11-30T15:40:12Z`. It uses the same `Z`
style as the history. `timespec="seconds"` avoids microseconds that would make
the displayed value noisier. The value is metadata; it is not used in the
summary.

### `HistoryStore` (lines 131–197)

#### `__init__` (lines 134–142)

```python
self.data_dir = Path(data_dir).expanduser().resolve()
self.data_dir.mkdir(parents=True, exist_ok=True)
```

`expanduser` allows `~` in a CLI path, `resolve` makes it absolute, and
`mkdir(parents=True, exist_ok=True)` creates the directory and all parents. The
store fails at startup if the directory cannot be created, rather than
discovering the problem on the first upload. A failure becomes a clean CLI
message in `main`.

#### `_path_for` (lines 144–152)

```python
if not HISTORY_ID_PATTERN.fullmatch(history_id):
    raise HistoryNotFoundError(f"No history with id {history_id!r}.")
return self.data_dir / f"{history_id}.json"
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `fullmatch` | The whole string must be exactly 32 lowercase hex characters. | `search` would allow `../../secrets` or extra characters. |
| Raise not-found for an invalid shape | An id that cannot exist is reported like a missing id. | It avoids confirming which paths exist and prevents a path from becoming a filesystem path. |
| `data_dir / ...` | Builds the one allowed filename. | The id is now constrained, so it cannot climb out of the data directory. |

This is the most security-sensitive function in the storage layer. Without the
regex, `GET /histories/../../etc/passwd` style input would be dangerous. With
it, only `data/<32 hex>.json` can ever be opened.

#### `save` (lines 154–176)

```python
for _attempt in range(10):
    candidate = secrets.token_hex(16)
    candidate_path = self.data_dir / f"{candidate}.json"
    if not candidate_path.exists():
        history_id = candidate
        path = candidate_path
        break
if path is None:
    raise OSError("could not allocate a unique history id")

document = {
    "version": 1,
    "id": history_id,
    "uploaded_at": utc_now_text(),
    "record_count": len(history),
    "history": history,
}
atomic_write_json(path, document)
return document
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `secrets.token_hex(16)` | 16 random bytes rendered as 32 hex characters. | `secrets` is for ids and tokens, unlike `random`, which is predictable. |
| 10 attempts | Retry the astronomically unlikely collision. | With 128 bits of randomness a collision is effectively impossible, but the loop makes uniqueness explicit. |
| `candidate_path.exists()` | Avoid overwriting an existing history. | A collision must never destroy someone else's upload. |
| `document` wrapper | Stores the history plus metadata. | The id and upload time are needed later; the version allows a future storage format. |
| `record_count` | Number of raw records. | The upload response and metadata can report it without loading the whole array first. |
| `atomic_write_json` | Writes the whole document safely. | A crash cannot leave a partial JSON file that would look like a real history. |

The file contains the **entire** uploaded history, not a precomputed summary.
That means one upload can answer for 2025, 2026, 2027 and any `top` value later.
The price is disk space and re-parsing on each request.

#### `load` (lines 178–197)

```python
path = self._path_for(history_id)
try:
    with path.open("r", encoding="utf-8") as file:
        document = json.load(file)
except FileNotFoundError as exc:
    raise HistoryNotFoundError(...) from exc
except json.JSONDecodeError as exc:
    raise OSError(f"stored history {history_id} is not valid JSON") from exc

if not isinstance(document, dict):
    raise OSError(...)
if document.get("id") != history_id:
    raise OSError(...)
if not isinstance(document.get("history"), list):
    raise OSError(...)
return document
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `_path_for` | Re-checks the id shape. | `load` is safe even if a caller forgot to validate. |
| UTF-8 open | Reads Unicode names correctly. | A platform-default encoding could corrupt them. |
| `FileNotFoundError` → `HistoryNotFoundError` | A missing file is a 404 at the HTTP layer. | A user who mistyped an id deserves "not found", not a traceback. |
| `JSONDecodeError` → `OSError` | A damaged file is a server/storage problem. | It is not the client's fault, so it should become a 500, not a 400. |
| Dict check | The stored document must be an object. | A JSON array or string cannot contain the metadata. |
| Id match check | The file's internal id must match its filename. | This catches accidental copies or edits. |
| History list check | The payload must be a list. | A stored object without records cannot produce a summary. |

`load` deliberately does **not** validate every play. That is done by
`parse_history` in the summary path, so the service can distinguish "file is
unreadable" (`storage_error`) from "file is readable but its records are bad"
(`stored_history_invalid`).

### `YearInMusicServer` (lines 200–217)

```python
class YearInMusicServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_class, store, max_body_bytes):
        self.store = store
        self.max_body_bytes = max_body_bytes
        self.quiet = False
        super().__init__(server_address, handler_class)
```

| Part | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `ThreadingHTTPServer` | One thread per request. | A slow upload does not block a health check or another reader. |
| `daemon_threads = True` | Worker threads do not keep the process alive. | Shutdown is not held hostage by a stuck client. |
| `allow_reuse_address = True` | Allows rebinding during development and tests. | Avoids waiting for `TIME_WAIT` after a restart. |
| `store` | The data directory object. | The handler reaches the storage through the server. |
| `max_body_bytes` | The upload limit. | The handler can reject an oversized body before reading it. |
| `quiet` | Suppresses request logs in tests. | Test output stays readable. |
| `super().__init__` | Binds the socket and sets up the base server. | Without it the server is not listening. |

### `YearInMusicHandler` (lines 220–656)

The handler is where HTTP meets the core. All route methods eventually call
`_run`, which is the error boundary.

#### Methods and `_run` (lines 223–279)

```python
def do_GET(self): self._run(self._handle_get)
def do_POST(self): self._run(self._handle_post)

def do_PUT(self): self._method_not_allowed()
def do_PATCH(self): self._method_not_allowed()
def do_DELETE(self): self._method_not_allowed()
def do_HEAD(self): self._method_not_allowed()
def do_OPTIONS(self): self._method_not_allowed()
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `do_GET` / `do_POST` | Dispatch the two supported methods. | These are the only methods with real routes. |
| The other `do_*` methods | Return 405 instead of the base class's 501. | 501 says "not implemented"; 405 says "this resource does not allow that method", which is the honest answer. |
| `_run(handler)` | Calls a route and converts exceptions. | Every route gets the same error behavior instead of repeating `try` blocks. |
| `except HttpError` | Sends the chosen status, code and message. | This is how deliberate errors become JSON responses. |
| `except (BrokenPipeError, ConnectionResetError)` | Marks the connection closed. | The client left; there is nobody to answer. |
| `except Exception` | Logs a traceback and sends a generic 500. | The client gets a clean error, while the server log keeps the diagnostic detail. |
| Generic message | "The server hit an unexpected error." | It does not leak file paths, stack traces or data. |

#### `_handle_get` (lines 281–326)

```python
parsed = urlsplit(self.path)
segments = [part for part in parsed.path.split("/") if part]

if parsed.path in ("/", "/index.html"): ...
if segments == ["health"]: ...
if not segments or segments[0] != "histories": raise 404
if len(segments) == 1: raise 405
history_id = segments[1]
if not HISTORY_ID_PATTERN.fullmatch(history_id): raise 404

if len(segments) == 2: metadata
if len(segments) == 3 and segments[2] == "year": HTML
if len(segments) == 3 and segments[2] == "year.json": JSON
raise 404
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `urlsplit` | Splits path from query. | `?year=2026` must not become part of a filename. |
| Non-empty segments | Ignores repeated slashes. | `/histories//id` should not crash the router. |
| `/` and `/index.html` | The upload page. | `/index.html` is a friendly alias. |
| `health` | A simple liveness check. | Useful for a process manager or a test. |
| Unknown first segment | 404. | There is no other API surface. |
| `/histories` with GET | 405 with `Allow: POST`. | GET cannot list histories by design. |
| Id regex check | A malformed id becomes 404 before storage. | It prevents path traversal and gives a consistent "not found". |
| Two segments | Metadata. | The user can inspect what is stored. |
| Three segments `year` / `year.json` | The HTML and JSON summaries. | Both use the same query and core. |
| Anything else | 404. | Unknown nested paths do not silently become summaries. |

#### `_handle_post` (lines 328–351)

```python
if segments == ["histories"]:
    self._handle_upload()
    return

if (
    parsed.path in ("/", "/index.html")
    or segments == ["health"]
    or (segments and segments[0] == "histories")
):
    raise HttpError(405, ... {"Allow": "GET"})
raise HttpError(404, "not_found", "No such endpoint.")
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Exact `/histories` | Only this path uploads. | A typo should not create a stored history. |
| Known page/health path with POST | 405. | The path exists, but the method is wrong. |
| Known `histories` subpath with POST | 405. | For example, POSTing to `/histories/{id}/year` is not supported. |
| Otherwise | 404. | Unknown paths are genuinely not found. |

The distinction between 404 and 405 is part of designing a clear API: 404 means
"no such resource"; 405 means "the resource exists but not for this method".

#### `_method_not_allowed` (lines 353–360)

```python
self._send_error(
    405,
    "method_not_allowed",
    f"{self.command} is not supported by this service.",
    {"Allow": "GET, POST"},
)
```

The `Allow` header tells a client which methods the service speaks. It is not
perfectly resource-specific (PUT on `/health` still sees `GET, POST`), but it
is still more useful than no header. The alternative would be a separate
allow-list per path; that is more precise but more code than this small service
needs.

#### `_handle_upload` (lines 364–393)

```python
history = self._read_json_body()
try:
    parse_history(history)
except ValueError as exc:
    raise HttpError(400, "invalid_history", str(exc)) from exc

try:
    document = self.server.store.save(history)
except OSError:
    logging.exception("Could not store uploaded history")
    raise HttpError(500, "storage_error", ...)

history_id = str(document["id"])
payload = {
    "id": history_id,
    "uploaded_at": document["uploaded_at"],
    "record_count": document["record_count"],
    "metadata_url": f"/histories/{history_id}",
    "json_url": f"/histories/{history_id}/year.json",
    "html_url": f"/histories/{history_id}/year",
}
self._send_json(201, payload, {"Location": f"/histories/{history_id}"})
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Read body | Parses framing and JSON. | No data is touched until the request is well formed. |
| `parse_history` validation | Checks every record before saving. | A malformed upload never receives an id, so a later request cannot fail because of it. |
| `save` | Writes the document and returns it. | The response can use the real id and timestamp. |
| `except OSError` | Turns a disk failure into 500 `storage_error`. | The client gets an honest failure instead of a crash. |
| Payload links | Absolute paths for metadata, JSON and HTML. | A client can follow the links without constructing paths itself. |
| `Location` | The canonical metadata URL. | It follows the `201 Created` convention. |
| `201` | A new resource was created. | `200` would hide the fact that the server stored something new. |

The upload response does **not** return the entire history. It returns the id
and the links. That keeps the response small and makes the id the capability
needed for later reads.

#### `_read_json_body` (lines 395–467)

```python
content_type = self.headers.get("Content-Type", "")
media_type = content_type.split(";", 1)[0].strip().lower()
if media_type != "application/json":
    self.close_connection = True
    raise HttpError(415, "unsupported_media_type", ...)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Split on `;` | Accepts `application/json; charset=utf-8`. | The charset parameter is optional and common. |
| `.strip().lower()` | Ignores case and surrounding spaces in the media type. | Header values are case-insensitive for the type. |
| `415` | The server does not support this body format. | A plain-text body is not a JSON history. |
| `close_connection = True` | Does not reuse a connection after an unread body. | Otherwise the next request could be parsed from leftover bytes. |

```python
length_text = self.headers.get("Content-Length")
if length_text is None:
    self.close_connection = True
    raise HttpError(411, "length_required", ...)
try:
    length = int(length_text)
except ValueError:
    raise HttpError(400, "invalid_content_length", ...)
if length < 0:
    raise HttpError(400, "invalid_content_length", ...)
if length > self.server.max_body_bytes:
    self.close_connection = True
    raise HttpError(413, "payload_too_large", ...)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Require `Content-Length` | The server needs to know how many bytes to read. | Without it, the server cannot know where the body ends. |
| `411` | "Length Required" is the specific status. | 400 would be less precise. |
| `int` conversion | Rejects `abc`, `1.5`, and other non-integers. | A header is text; it must be parsed. |
| Negative check | A negative length is invalid. | Reading a negative number of bytes is meaningless. |
| Size check before read | Rejects an oversized body without loading it. | This is the resource guard against a huge upload. |
| `413` | "Content Too Large" is the right semantic. | The body is too big, not malformed. |
| Close on framing errors | The unread body cannot contaminate the next request. | Connection reuse would be unsafe. |

```python
raw_body = self.rfile.read(length)
if len(raw_body) != length:
    self.close_connection = True
    raise HttpError(400, "incomplete_body", ...)

try:
    text = raw_body.decode("utf-8-sig")
except UnicodeDecodeError as exc:
    raise HttpError(400, "invalid_encoding", ...) from exc

try:
    return json.loads(text)
except json.JSONDecodeError as exc:
    raise HttpError(
        400,
        "invalid_json",
        f"Body is not valid JSON: {exc.msg} at line {exc.lineno}, column {exc.colno}.",
    ) from exc
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `rfile.read(length)` | Reads exactly the declared number of bytes. | It does not guess where the body ends. |
| Length comparison | Detects a client that disconnected early. | Otherwise `json.loads` might see a truncated body and report a confusing syntax error. |
| `utf-8-sig` | Accepts UTF-8 and an optional BOM. | Some Windows editors add a BOM; normal UTF-8 still works. |
| Decode error → 400 | The body is not UTF-8. | 415 is about media type; 400 is about the actual bytes being invalid for that type. |
| `json.loads` | Converts text to Python data. | The next layer validates the shape. |
| Error includes line and column | Helps a human fix the upload. | The exception already computes those positions. |

**Why not support chunked transfer encoding?** It would require a chunk parser
and careful handling of trailers. This service is small, and `curl
--data-binary @file` and the browser's `fetch` both send a `Content-Length`.
Documenting 411 is more honest than half-supporting chunked bodies.

#### `_load_document`, `_metadata`, `_send_year` (lines 471–520)

```python
def _load_document(self, history_id):
    try:
        return self.server.store.load(history_id)
    except HistoryNotFoundError as exc:
        raise HttpError(404, "history_not_found", str(exc)) from exc
    except OSError:
        logging.exception("Could not read history %s", history_id)
        raise HttpError(500, "storage_error", ...)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Not found → 404 | The id does not name a stored history. | A miss is a client-visible absence, not a server failure. |
| Other OSError → 500 | The file exists but cannot be read or parsed. | The client did nothing wrong; the server should report its own problem. |
| `logging.exception` | Keeps the diagnostic traceback server-side. | The client gets a clean message without internals. |

```python
def _metadata(self, document):
    history_id = str(document["id"])
    history = document["history"]
    return {
        "id": history_id,
        "uploaded_at": document["uploaded_at"],
        "record_count": len(history),
        "json_url": ...,
        "html_url": ...,
    }
```

This is intentionally not the raw history. The metadata endpoint tells a client
what it has and where to ask for the summary. `len(history)` is the authoritative
count of stored records.

```python
def _send_year(self, query, history_id, as_html):
    params = parse_qs(query, keep_blank_values=True)
    year = self._year_parameter(params)
    top = self._top_parameter(params)

    document = self._load_document(history_id)
    try:
        plays = parse_history(document["history"])
    except ValueError:
        logging.exception(...)
        raise HttpError(500, "stored_history_invalid", ...)

    summary = build_year_summary(plays, year, top)
    if as_html:
        self._send_html(200, render_year_page(summary))
    else:
        self._send_json(200, summary)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `parse_qs(..., keep_blank_values=True)` | Parses `?year=2026&top=5`; a blank value must be distinguishable from a missing key. | Without `keep_blank_values`, `?year=` would disappear and could be misdiagnosed. |
| Validate before loading | Bad query parameters get a 400 without reading a file. | Wastes less work and gives a precise error. |
| Load document | Finds the history by id. | Missing id becomes 404. |
| Re-parse stored records | A file edited on disk is checked again. | The service does not trust a file just because it once wrote it. |
| `stored_history_invalid` | A damaged record inside an otherwise readable file. | This is a server-side data problem, hence 500. |
| Build summary once | Both JSON and HTML use the same object. | They cannot display different totals. |
| `as_html` branch | Only the final renderer differs. | The parameters, loading and counting are shared. |

#### `_year_parameter` and `_top_parameter` (lines 522–584)

```python
values = params.get("year")
if values is None or values == [""]:
    raise HttpError(400, "missing_year", ...)
if len(values) > 1:
    raise HttpError(400, "duplicate_parameter", ...)
try:
    year = int(values[0])
except ValueError:
    raise HttpError(400, "invalid_year", ...)
if not 1 <= year <= 9999:
    raise HttpError(400, "invalid_year", ...)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Missing or blank | The year is required. | There is no safe default year. |
| Duplicate | `?year=2026&year=2025` is ambiguous. | Rejecting it avoids silently choosing one. |
| `int` | Only whole numbers are accepted. | `2026.5` and `twenty-six` are not years. |
| Range 1–9999 | Matches four-digit calendar years. | A nonsense year would just return an empty summary; a clear 400 is more helpful. |

```python
values = params.get("top")
if values is None:
    return DEFAULT_TOP
if values == [""]:
    raise HttpError(400, "invalid_top", ...)
if len(values) > 1:
    raise HttpError(400, "duplicate_parameter", ...)
try:
    top = int(values[0])
except ValueError:
    raise HttpError(400, "invalid_top", ...)
if top < 0:
    raise HttpError(400, "invalid_top", ...)
return top
```

`top` is optional and defaults to 5. Zero is allowed and means "show the totals
and months, but no artist/track rows". Negative values are rejected because
Python's negative slicing would mean something else. There is no upper bound in
the API; a huge number simply returns every available artist or track, so it
cannot allocate an arbitrarily large result.

#### Response helpers (lines 588–650)

```python
def _send(self, status, body, content_type, headers=None):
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
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `Content-Type` | Tells the client how to interpret the bytes. | A browser would guess or download the file. |
| `Content-Length` | The exact body size. | HTTP/1.1 connection reuse needs it. |
| `Cache-Control: no-store` | Do not cache personal histories. | A shared browser could otherwise keep a summary. |
| Extra headers | `Location`, `Allow`, security headers. | Different responses need different metadata. |
| `wfile.write` | Sends the body. | A disconnected client should not crash the server. |

```python
body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
merged = dict(JSON_SECURITY_HEADERS)
merged.update(headers or {})
self._send(status, body, "application/json; charset=utf-8", merged)
```

JSON is UTF-8, not ASCII-escaped, and compact. `ensure_ascii=False` keeps names
such as `Été Sans Fin` readable. Merging security headers happens on every
response, including errors.

```python
merged = dict(HTML_SECURITY_HEADERS)
merged.update(headers or {})
self._send(status, document.encode("utf-8"), "text/html; charset=utf-8", merged)
```

The HTML response gets the CSP and `X-Frame-Options: DENY`. The JSON response
gets `nosniff` and `no-referrer`.

```python
payload = {
    "error": {
        "status": status,
        "code": code,
        "message": message,
    }
}
self._send_json(status, payload, headers)
```

Every deliberate error uses one envelope. A client can always read
`error.status`, `error.code` and `error.message`. Even an HTML page request
returns JSON on failure; the README documents that so a browser user sees the
message rather than an HTML error page that is hard to parse.

#### `log_message` (lines 652–656)

```python
if getattr(self.server, "quiet", False):
    return
super().log_message(format, *args)
```

Tests set `quiet=True`; normal runs keep the standard request log. `getattr`
with a default makes the handler safe even if it is used with a server that
does not define `quiet`.

### `create_server`, CLI helpers and `main` (lines 659–757)

```python
store = HistoryStore(data_dir)
server = YearInMusicServer((host, port), YearInMusicHandler, store, max_body_bytes)
server.quiet = quiet
return server
```

`create_server` is the seam the tests use. They can start the real server on
port 0, use a temporary data directory, and set a small upload limit without
going through `argparse` or binding port 8000.

```python
def positive_int(text):
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return value
```

This validates `--max-upload-mb`: zero or negative would make uploads
impossible or nonsensical. `argparse` turns the error into a usage message and
exit status 2.

```python
def port_argument(text):
    value = int(text)
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return value
```

Port 0 is intentionally not allowed on the command line, even though tests use
it internally through `create_server`. A user asking for port 0 would get a
random port and might not know where to connect. Tests already know how to read
the bound port from the server object.

`main`:

```python
parser.add_argument("--host", default="127.0.0.1", ...)
parser.add_argument("--port", type=port_argument, default=DEFAULT_PORT, ...)
parser.add_argument("--data-dir", type=Path,
                    default=Path(__file__).resolve().with_name("data"), ...)
parser.add_argument("--max-upload-mb", type=positive_int,
                    default=DEFAULT_MAX_UPLOAD_MB, ...)
args = parser.parse_args(argv)
```

| Option | Default | Why |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Local by default; not accidentally exposed to a network. |
| `--port` | `8000` | Required by the task. |
| `--data-dir` | `data/` next to the script | Works no matter which directory the process is started from. |
| `--max-upload-mb` | `50` | Generous for real histories, bounded for safety. |

```python
try:
    server = create_server(...)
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
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Startup catch | A port already in use or an unwritable data directory becomes one clean error. | Otherwise the user sees a traceback. |
| Printed address | Shows the real host and port, including the bound port if it is not 8000. | Helpful in a container or behind a port mapping. |
| `serve_forever` | The blocking request loop. | Without it the process exits immediately. |
| `KeyboardInterrupt` | Ctrl+C is a normal stop. | It should not print a traceback. |
| `finally: server_close` | Releases the socket. | A restarted process can bind again promptly. |

---

## 6. `webpage.py`, section by section

This file is mostly CSS. The important idea is that the pages are
self-contained: no external CSS, fonts, images, or scripts. The service works
without an internet connection.

### Constants and style (lines 1–266)

| Section | Lines | Purpose |
| --- | --- | --- |
| `MONTH_KEYS`, `MONTH_LABELS` | 13–27 | Fixed `"01"`…`"12"` keys and `Jan`…`Dec` labels for the chart. |
| Color variables | 30–39 | A dark theme with purple and mint accents. |
| Layout | 40–91 | Full-height background, centered content, responsive hero text. |
| Panels and total card | 92–130 | The large minutes number and the three summary sections. |
| Artist and track rows | 131–175 | Rank, name, value; grid columns keep the numbers aligned. |
| Month chart | 176–202 | Twelve equal columns, bars aligned to the bottom. |
| Forms | 212–244 | File input, year/top fields, submit button, status line. |
| Mobile rules | 259–265 | One-column form and smaller chart labels below 620 px. |

The bar widths are computed as percentages in Python and written into inline
`style` attributes. That is safe because the only value is a number calculated
from the summary, not user text.

### `HOME_SCRIPT` (lines 268–313)

```javascript
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = document.getElementById("history-file").files[0];
  ...
  const text = await file.text();
  const response = await fetch("/histories", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: text
  });
  const data = await response.json();
  if (!response.ok) { throw new Error(data.error.message); }
  window.location.assign(data.html_url + "?year=" + ... + "&top=" + ...);
});
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `preventDefault` | The browser does not do a normal form POST. | A normal form would send `multipart/form-data`, which the API does not accept. |
| `file.text()` | Reads the chosen file as text. | The API wants raw JSON, not a file-upload envelope. |
| `fetch` with JSON header | Sends the raw text as the body. | This matches the `curl --data-binary` example. |
| `response.json()` | Reads the JSON response. | Success and error both have JSON. |
| `!response.ok` | Treats 4xx/5xx as errors. | A failed upload must not redirect to a broken page. |
| `data.error.message` | Shows the server's explanation. | The user learns what was wrong. |
| `textContent` | Writes the message as plain text. | It cannot inject HTML if the message contains markup. |
| `window.location.assign` | Navigates to the HTML summary. | The result is a shareable URL. |
| `encodeURIComponent` | Encodes year and top. | Even though they are numbers in the form, the code does not trust string concatenation. |

### `escape`, `number`, `page` (lines 316–342)

```python
def escape(value):
    return html.escape(str(value), quote=True)

def number(value):
    return f"{value:,}"

def page(title, body, script=""):
    return (
        "<!doctype html>\n"
        ...
        f"<title>{escape(title)}</title>\n"
        f"<style>{PAGE_STYLE}</style>\n"
        ...
        f"{body}\n"
        f"{script}\n"
        ...
    )
```

| Function | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `escape` | Converts `&`, `<`, `>`, `"` and `'` to entities. | Artist and track names are untrusted. Without escaping, `<script>` in a name would execute. |
| `number` | Adds comma separators. | `41330` becomes `41,330`, which is easier to read. |
| `page` | Wraps content in a complete document with charset, viewport and style. | Every page gets the same valid structure. |

`quote=True` matters because some values could appear in attributes. The
summary values currently go into text, but using the safe default everywhere is
simpler than remembering which context is which.

### `render_home_page` (lines 345–411)

The body contains:

- a hero with the service name;
- a form with a required file input, a year input defaulting to the current
  year, and a `top` input defaulting to 5;
- a short explanation that the link is the only key;
- a `curl` example;
- a footer repeating the counting rules.

| Detail | Why it is there |
| --- | --- |
| `accept=".json,application/json"` | Hints the file picker, though it is not a security control. |
| `min="1" max="9999"` on year | Client-side help; the server still validates. |
| `min="0" max="100"` on top | The page offers a practical range; the API itself has no upper bound. |
| `&amp;` in the `curl` example | HTML requires `&` to be escaped in text. |
| The form has no `action`/`method` | JavaScript handles the submit; the API can still be used without the page. |

The page is intentionally not the API. A user can upload and get a link; a
script can use `curl` or any HTTP client directly.

### `render_year_page` (lines 414–526)

```python
year = int(summary["year"])
minutes = int(summary["minutes"])
artists = summary["top_artists"]
tracks = summary["top_tracks"]
months = summary["minutes_by_month"]

max_artist_minutes = max(
    (int(artist["minutes"]) for artist in artists), default=0
)
```

The page trusts the summary's shape because it is produced by
`build_year_summary`. `default=0` handles an empty top list, which happens for
`top=0` or a year with no plays.

```python
for rank, artist in enumerate(artists, start=1):
    name = escape(artist["name"])
    artist_minutes = int(artist["minutes"])
    width = artist_minutes / max_artist_minutes * 100 if max_artist_minutes else 0.0
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Rank starts at 1 | Human numbering. | The page should not show rank 0. |
| `escape` before interpolation | The name is safe text. | Without it, a track or artist could inject HTML or JavaScript. |
| Width from displayed minutes | The bar is proportional to what is shown. | Using raw milliseconds would be more precise, but the displayed number and bar would disagree. The page is a visual summary, not the ranking source. |
| Zero maximum | Avoids division by zero. | If every displayed artist has 0 minutes, all bars are 0%. |

The track list uses the same rank pattern and escapes both the title and the
artist. The number of plays is an integer and uses `number()` for commas.

```python
max_month = max((int(value) for value in months.values()), default=0)
for key, label in zip(MONTH_KEYS, MONTH_LABELS):
    value = int(months.get(key, 0))
    height = value / max_month * 100 if max_month else 0.0
```

All twelve months are rendered. `months.get(key, 0)` is defensive: the core
always returns all twelve, but the renderer does not crash if a future change
returns a partial object.

```python
body = f"""
...
<span class="total-number">{number(minutes)}</span>
...
"""
return page(f"{year} in music", body)
```

The final page contains the total, the top artists, the top tracks and the
month chart. It has no external assets. The footer repeats the counting rules
and warns that anyone with the link can open the page.

The year page deliberately has no JavaScript at all. It is static HTML returned
by the server, so it works with JavaScript disabled and cannot run user text as
code. The home page needs a tiny script only because it reads a local file and
sends its raw contents; the API itself does not require JavaScript.

---

## 7. `test_task4.py`, grouped by class

The suite uses the real server, not a mocked handler. That means the tests
exercise socket handling, HTTP headers, status codes, JSON encoding and disk
storage together.

### `ServiceTestCase`

This base class:

1. creates a temporary data directory;
2. starts `create_server("127.0.0.1", 0, ...)` on an ephemeral port;
3. runs `serve_forever` in a daemon thread;
4. builds `self.base_url` from the bound address;
5. shuts the server down in `tearDown`;
6. provides `request`, `post_history`, `upload`, `get_json` and
   `assert_error` helpers.

Port 0 asks the OS for any free port. That avoids collisions with a real
service on 8000 and lets tests run in parallel in principle. The server is
quiet so expected error tests do not fill the output with request logs.
`_restart_server` stops the server and starts a new one against the same
temporary directory, which is how the persistence test is real rather than
simulated.

### `CoreTests` (7 tests)

| Test | What it proves |
| --- | --- |
| `test_small_history_matches_hand_computed_summary` | The exact summary for the hand-built seven-record history. |
| `test_short_and_podcast_plays_are_excluded` | 29,999 ms and a podcast do not appear. |
| `test_other_years_are_excluded` | A 2025 play is not counted in 2026. |
| `test_top_limit_and_zero` | `top=1` limits; `top=0` gives empty lists. |
| `test_ranking_uses_raw_milliseconds` | 119 s beats 61 s even though both display 1 minute. |
| `test_rejects_non_list_history` | A JSON object is not a history. |
| `test_rejects_bad_record_with_its_number` | An error names `record 2`. |

### `UploadTests` (9 tests)

| Test | What it proves |
| --- | --- |
| `test_upload_returns_id_and_links` | `201`, a 32-hex id, record count, three links and `Location`. |
| `test_upload_accepts_json_with_charset` | `application/json; charset=utf-8` is accepted. |
| `test_upload_accepts_empty_history` | `[]` is valid and stores 0 records. |
| `test_invalid_json_is_400` | Broken JSON becomes `invalid_json`. |
| `test_non_list_history_is_400` | An object becomes `invalid_history` and mentions "JSON list". |
| `test_bad_record_is_400_and_names_the_record` | A bad timestamp is `invalid_history` and names record 1. |
| `test_wrong_content_type_is_415` | `text/plain` becomes `unsupported_media_type`. |
| `test_oversized_body_is_413` | A body over the limit becomes `payload_too_large` before reading it. |
| `test_missing_content_length_is_411` | A raw socket request with no `Content-Length` gets `length_required`. |

The 411 test uses a raw socket because `urllib` normally adds `Content-Length`
for a body. It sends an incomplete HTTP request and checks the first response
line and the error code in the body.

### `SummaryEndpointTests` (9 tests)

| Test | What it proves |
| --- | --- |
| `test_json_summary_matches_task_3_shape` | The exact JSON object and `application/json` content type. |
| `test_top_parameter` | `top=1` returns one artist and one track. |
| `test_top_zero` | `top=0` returns empty lists but keeps totals and months. |
| `test_year_without_plays` | 2024 gives 0 minutes, empty lists, twelve zero months. |
| `test_html_page_contains_the_required_parts` | Total, artists, tracks, month chart and CSP header. |
| `test_html_escapes_uploaded_names` | `<script>` becomes `&lt;script&gt;`; `&` becomes `&amp;`. |
| `test_unicode_survives_json_and_html` | `Été Sans Fin` and `Zoë Mirel` survive both formats. |
| `test_metadata_endpoint` | The metadata id, record count and links. |
| `test_history_survives_a_restart` | The same id still returns the same summary after a real stop/start. |

### `ErrorTests` (15 tests)

| Test | What it proves |
| --- | --- |
| `test_missing_year_is_400` | `missing_year`. |
| `test_blank_year_is_400` | `?year=` is also `missing_year`. |
| `test_non_numeric_year_is_400` | `year=twenty-six` is `invalid_year`. |
| `test_out_of_range_year_is_400` | `year=0` is `invalid_year`. |
| `test_duplicate_year_is_400` | Two `year` values are `duplicate_parameter`. |
| `test_negative_top_is_400` | `top=-1` is `invalid_top`. |
| `test_non_numeric_top_is_400` | `top=many` is `invalid_top`. |
| `test_unknown_id_is_404` | A valid-shaped but unused id is `history_not_found`. |
| `test_invalid_id_is_404` | `not-an-id` is also `history_not_found`, not a crash. |
| `test_unknown_path_is_404` | `/nope` is `not_found`. |
| `test_get_histories_is_405` | There is no listing endpoint. |
| `test_post_to_year_page_is_405` | The HTML page is read-only. |
| `test_put_is_405_with_allow_header` | Unsupported methods are 405, not 501. |
| `test_corrupt_stored_file_is_500` | A truncated file becomes `storage_error`. |
| `test_corrupt_stored_record_is_500` | A valid file with a bad record becomes `stored_history_invalid`. |

The two corruption tests deliberately edit files in the temporary data
directory. They prove that a damaged disk file is handled as a server error
instead of producing a traceback or a misleading `200`.

### `RealDataTests` (1 optional test)

The test suite imports `../task3/history.json` when it exists. It uploads the
real 6.3 MB file, checks the 14,772 record count, fetches the 2026 JSON, and
asserts:

- 41,330 minutes;
- The Copper Foxes first with 4,208 minutes;
- Cold Coffee first with 296 plays;
- twelve month keys;
- the monthly floors sum to 41,322, not 41,330;
- the metadata record count;
- the HTML total, artist and track.

If only `task4/` is copied somewhere, this one test is skipped. The other 42
tests still exercise the service on synthetic data.

### `PageTests` (2 tests)

| Test | What it proves |
| --- | --- |
| `test_home_page` | `/` is HTML and contains the upload form. |
| `test_health` | `/health` returns `{"status":"ok"}`. |

The suite has 43 tests in total. All of them pass with the provided data.

---

## 8. A tiny end-to-end trace

This uses the `SMALL_HISTORY` from `test_task4.py`.

### The input

| # | Timestamp | ms | Track / artist | Counted in 2026? |
| --- | --- | ---: | --- | --- |
| 1 | `2026-01-01T00:00:00Z` | 60,000 | Alpha Song / Alpha | yes |
| 2 | `2026-01-02T00:00:00Z` | 60,000 | Alpha Song / Alpha | yes |
| 3 | `2026-02-01T00:00:00Z` | 30,000 | Beta Song / Beta | yes, exactly at the boundary |
| 4 | `2026-03-01T00:00:00Z` | 29,999 | Too Short / Beta | no, under 30,000 |
| 5 | `2026-04-01T00:00:00Z` | 500,000 | `null` / `null` podcast | no, podcast |
| 6 | `2025-12-31T23:59:59Z` | 600,000 | Old Song / Old Artist | no, wrong year |
| 7 | `2026-12-31T23:59:59Z` | 30,000 | Beta Song / Beta | yes |

### Upload

```http
POST /histories HTTP/1.1
Host: 127.0.0.1:8000
Content-Type: application/json
Content-Length: <the byte length>

[ ... the seven records ... ]
```

The handler:

1. checks the content type and length;
2. reads and decodes the JSON;
3. calls `parse_history`, which validates all seven records;
4. generates an id, for example `"0123456789abcdef0123456789abcdef"`;
5. writes `data/0123456789abcdef0123456789abcdef.json`;
6. returns `201` and:

```json
{
  "id": "0123456789abcdef0123456789abcdef",
  "uploaded_at": "2026-11-30T15:40:12Z",
  "record_count": 7,
  "metadata_url": "/histories/0123456789abcdef0123456789abcdef",
  "json_url": "/histories/0123456789abcdef0123456789abcdef/year.json",
  "html_url": "/histories/0123456789abcdef0123456789abcdef/year"
}
```

The id above is only illustrative. Real ids come from `secrets.token_hex(16)`.

### The summary

Request:

```http
GET /histories/0123456789abcdef0123456789abcdef/year.json?year=2026&top=5
```

The counted plays are 1, 2, 3 and 7:

```text
60,000 + 60,000 + 30,000 + 30,000 = 180,000 ms
180,000 // 60,000 = 3 minutes
```

Artists:

| Artist | Milliseconds | Minutes | Sort key |
| --- | ---: | ---: | --- |
| Alpha | 60,000 + 60,000 = 120,000 | 2 | `(-120000, "Alpha")` |
| Beta | 30,000 + 30,000 = 60,000 | 1 | `(-60000, "Beta")` |

Tracks:

| Track / artist | Plays | Sort key |
| --- | ---: | --- |
| Alpha Song / Alpha | 2 | `(-2, "Alpha Song", "Alpha")` |
| Beta Song / Beta | 2 | `(-2, "Beta Song", "Beta")` |

The two tracks tie at 2 plays, so the name decides: `Alpha Song` comes before
`Beta Song`.

Months:

| Month | Milliseconds | Minutes |
| --- | ---: | ---: |
| 01 | 120,000 | 2 |
| 02 | 30,000 | 0 |
| 12 | 30,000 | 0 |
| all others | 0 | 0 |

The response is:

```json
{
  "year": 2026,
  "minutes": 3,
  "top_artists": [
    {"name": "Alpha", "minutes": 2},
    {"name": "Beta", "minutes": 1}
  ],
  "top_tracks": [
    {"name": "Alpha Song", "artist": "Alpha", "plays": 2},
    {"name": "Beta Song", "artist": "Beta", "plays": 2}
  ],
  "minutes_by_month": {
    "01": 2, "02": 0, "03": 0, "04": 0, "05": 0, "06": 0,
    "07": 0, "08": 0, "09": 0, "10": 0, "11": 0, "12": 0
  }
}
```

The total is 3 minutes, while the monthly values add to 2. February and
December each contributed 30,000 ms, which is half a minute and is lost when
each month is floored separately. This is the same phenomenon as 41,330 vs
41,322 in the real data.

### The HTML page

The same request to `/year` renders:

- the total `3` in `total-number`;
- Alpha at 100% bar width and Beta at 50%, because Alpha has 2 displayed
  minutes and the maximum is 2;
- the two tracks with their artist names and play counts;
- twelve month labels; January is 100%, February and December are 0%.

Every uploaded name goes through `html.escape`. A track named
`<script>alert(1)</script>` is displayed as text, not executed.

### Restart

The test stops the server with `shutdown()` and `server_close()`, then starts a
new `YearInMusicServer` against the same temporary directory. The new process
has no in-memory index; it simply opens `data/{id}.json` when asked. The same
id returns the same summary. That is the whole persistence design.

### Real-file smoke test

I also ran the service manually against the provided `../task3/history.json`:

- upload: `201`, 14,772 records;
- 2026 JSON: 41,330 minutes;
- top artist: The Copper Foxes, 4,208 minutes;
- top track: Cold Coffee by The Copper Foxes, 296 plays;
- month keys: 12; their sum: 41,322;
- HTML: total, artist and track all present;
- restart: the same id returned an identical summary.

The normal default is port 8000. On this machine port 8000 was already used by
an unrelated local application, so the manual check used `--port 8123`; the
default remains 8000 as required.

---

## 9. Glossary

### HTTP terms

| Term | Meaning here |
| --- | --- |
| **HTTP** | The request/response protocol a browser and this server speak. |
| **Request** | A method, path, headers and optional body, for example `POST /histories`. |
| **Response** | A status code, headers and a body. |
| **GET** | Read something. It should not change server state. |
| **POST** | Send data to create something. Here, store a history. |
| **Status code** | A three-digit result: `200` OK, `201` Created, `400` Bad Request, `404` Not Found, `405` Method Not Allowed, `411` Length Required, `413` Content Too Large, `415` Unsupported Media Type, `500` Internal Server Error. |
| **Endpoint** | One method-plus-path pair, such as `GET /health`. |
| **Route** | The code that chooses which endpoint handles a request. |
| **Query string** | The part after `?`, such as `year=2026&top=5`. |
| **URL encoding** | Percent-encoding reserved characters, done by `encodeURIComponent` in the browser. |
| **Header** | Metadata on a request or response. `Content-Type`, `Content-Length`, `Location` and `Allow` are used here. |
| **`Content-Type`** | The media type of the body, for example `application/json; charset=utf-8`. |
| **`Content-Length`** | The exact body length in bytes. |
| **`Location`** | The URL of a newly created resource, sent with `201`. |
| **`Allow`** | The methods a resource accepts, sent with `405`. |
| **`Cache-Control: no-store`** | Do not keep this response in a cache. |
| **CSP** | Content Security Policy: a response header that limits what the page may load or execute. |
| **`X-Frame-Options: DENY`** | The page may not be embedded in a frame. |
| **`nosniff`** | Do not guess a different content type from the bytes. |
| **Idempotent** | Repeating a request has the same effect. GET is idempotent; POST here creates a new history each time. |

### Python and storage terms

| Term | Meaning here |
| --- | --- |
| **`ThreadingHTTPServer`** | A standard-library server that handles each connection in a thread. |
| **Handler** | The class that receives one HTTP request and writes one response. |
| **Daemon thread** | A thread that does not prevent the process from exiting. |
| **Socket** | The operating-system endpoint a server binds to a host and port. |
| **Ephemeral port** | A temporary free port, used by tests with port `0`. |
| **`Path`** | A filesystem path object with methods such as `open` and `parent`. |
| **`secrets.token_hex(16)`** | 16 cryptographically random bytes written as 32 lowercase hex characters. |
| **Capability URL** | A URL whose secret id is the only authorization needed. |
| **Path traversal** | An attack using `../` to escape an intended directory. The id regex prevents it. |
| **Atomic replace** | `os.replace` renames a complete temporary file over the destination in one step. |
| **`fsync`** | Ask the operating system to flush file data to durable storage. |
| **UTF-8** | The encoding that represents `É`, `ë`, `ø` and other Unicode characters. |
| **UTF-8 BOM** | An optional byte-order mark; `utf-8-sig` accepts and removes it. |
| **JSON** | The data format for the history and the API. |
| **JSON object / array** | `{...}` maps keys to values; `[...]` is an ordered list. |
| **HTML escaping** | Replacing `&`, `<`, `>` and quotes with entities so text cannot become markup. |
| **XSS** | Cross-site scripting: injecting executable JavaScript through user text. Escaping and CSP defend against it. |
| **`argparse`** | The standard-library command-line option parser. |
| **`ArgumentTypeError`** | The exception that turns a bad CLI value into a usage error and exit code 2. |
| **Exit code** | `0` means success; non-zero means failure. |

### Domain terms

| Term | Meaning here |
| --- | --- |
| **Play** | One record in the history, with a timestamp and `ms_played`. |
| **Podcast** | A record where both metadata names are `null`. |
| **Counted play** | Music, in the requested year, with at least 30,000 ms. |
| **Floor division** | `//` discards the remainder. |
| **Raw milliseconds** | The unrounded value used for ranking and totals. |
| **Deterministic tie-break** | A fixed rule so equal values always have the same order. |

---

## 10. Design decisions and trade-offs

1. **Standard library instead of a framework.**
   `ThreadingHTTPServer` is enough for six endpoints and needs no install. A
   framework such as Flask would shorten routing, but would add a dependency
   and hide some HTTP details that this task is partly about. The trade-off is
   more manual routing and framing code.

2. **Store the raw history instead of a summary.**
   A summary for 2026 cannot answer a later request for 2025 or `top=10`. The
   full array can. The price is disk space and a re-parse on each request. For
   6.3 MB and 15,000 records that is fine. A production service might store
   per-year aggregates and the raw data, or use a database with indexes.

3. **Random ids as capabilities.**
   There are no accounts. A 128-bit random id is unguessable, and anyone with
   the link can read the history. This keeps the service small and matches the
   task's "for example an id" suggestion. The trade-off is no revocation, no
   ownership and no listing. The README says so.

4. **Validate before writing.**
   A malformed upload never gets an id. That means a later request cannot fail
   because of a history that was stored in a bad state. The trade-off is that
   the server does a full validation pass before it can start writing.

5. **Atomic writes.**
   The temp-file-plus-`os.replace` pattern prevents a reader from seeing half a
   JSON document. `fsync` makes the result more durable. This is not a database
   transaction and does not coordinate multiple server processes, but for one
   file per upload it is the right level of care.

6. **Strict request framing.**
   `Content-Length` is required and checked before reading. A huge body gets
   `413`; a missing length gets `411`; a wrong type gets `415`. This is less
   flexible than accepting chunked or multipart uploads, but it is predictable,
   bounded, and easy to test. The browser page sends raw JSON, so multipart
   would add parsing code with no user benefit.

7. **JSON errors even on HTML routes.**
   A browser request to `/year` that fails returns JSON. This is not the most
   beautiful browser experience, but it is consistent for API clients and
   `curl`. A production service might content-negotiate an HTML error page for
   `Accept: text/html`. The README documents the current behavior.

8. **Recompute on every read.**
   The service parses and aggregates the stored history for each summary
   request. This is simple and always reflects the stored data. The trade-off
   is CPU per request. For 15,000 records it is milliseconds; at a much larger
   scale I would cache per-year results or precompute them on upload.

9. **Escape and a restrictive CSP.**
   Track and artist names are user data. `html.escape(..., quote=True)` handles
   HTML contexts; the CSP limits scripts and connections; `X-Frame-Options`
   blocks framing. The page still uses inline CSS and one inline script, so the
   CSP allows `'unsafe-inline'` for those. A stricter production policy would
   use a nonce or hashes for the script and style.

10. **One process per data directory.**
    Atomic replace makes individual writes safe, but two servers writing the
    same directory have no coordination beyond the random id. The README says
    one process should own a data directory. A real deployment would use a
    database or a shared locking layer.

11. **The HTML is intentionally static on the year page.**
    It shows the summary, not a live editor. The only JavaScript is the home
    page upload helper. This keeps the shareable page simple and robust.

---

## 11. Five interview questions and strong answers

### Q1. Why store the whole history instead of the computed year summary?

Because the same upload can be asked for different years and different `top`
values. Task 3's file contains 2025, 2026 and 2027 records, and the API lets a
caller choose any year. If I stored only the 2026 summary, a request for 2025
would have no data to compute from. The raw array also lets me change the
counting rules later without re-uploading, at the cost of more disk space and a
re-parse per request. For this size that is a good trade.

### Q2. How does the atomic write work, and what does it not guarantee?

`atomic_write_json` creates a temporary file in the same directory, writes and
flushes the JSON, calls `os.fsync`, then uses `os.replace` to rename it over the
destination. A reader sees either the old complete file or the new complete
file, never a partially written new one. It does not guarantee that a power
failure preserves the directory entry immediately, and it does not coordinate
multiple processes. For one file per upload on a local disk, it removes the
important failure mode: a half-written JSON file that later looks like a real
history.

### Q3. Why check `Content-Length` before reading the body?

Because the server should not allocate or read an unbounded amount of memory
for an untrusted request. The length is compared to `--max-upload-mb` before
`rfile.read`, so an oversized request gets `413` without loading it. A missing
length gets `411`, because this server does not implement chunked decoding. The
trade-off is that clients must send a length and cannot stream an unknown-size
body. `curl --data-binary` and the browser `fetch` both send one.

### Q4. How do you protect the HTML page from a malicious track name?

I escape every name with `html.escape(..., quote=True)` before inserting it.
That turns `<script>` into `&lt;script&gt;` and quotes into entities, so the
browser displays text instead of creating elements. The upload status line uses
`textContent`, not `innerHTML`, so an error message cannot inject markup. The
response also sends a Content Security Policy, `X-Frame-Options: DENY`,
`nosniff`, and no external assets are loaded. No single one of those is the
only defense; together they make an injection much harder.

### Q5. How do you choose between 400, 404, 405, 415 and 500 here?

I use the status that describes who is wrong:

- `400` for a malformed request: bad JSON, a bad record, a missing or invalid
  `year`, a negative `top`, or a duplicate parameter.
- `404` for a resource that does not exist: an unknown path or an id with no
  stored history.
- `405` for a real resource with the wrong method, with an `Allow` header.
- `411` when the framing is incomplete because `Content-Length` is missing.
- `413` when the body exceeds the configured limit.
- `415` when the body's media type is not JSON.
- `500` when the server cannot read or write its own storage, or when an
  unexpected bug occurs. The generic message does not leak a traceback.

The important part is that every error uses the same JSON envelope, so a client
can handle all of them uniformly.

---

## 12. Questions to test yourself

1. What exact status and error code does an upload with `Content-Type:
   text/plain` get, and why not `400`?
2. Why is the id checked with a regex even though `HistoryStore.load` also
   builds the path? What attack does that stop?
3. Why can the JSON summary and the HTML page never disagree about the total?
4. What happens to a play of exactly 30,000 ms? What happens at 29,999 ms?
5. How does the service still return the same summary after a restart if it
   keeps no in-memory index?
6. Why does the monthly chart add up to 41,322 while the total is 41,330?
7. Why does the browser upload use JavaScript instead of a normal HTML form
   submission?
8. What would you change to let several server processes share one data
   directory safely?

If you can answer these and explain the request lifecycle without looking, you
can explain task 4.
