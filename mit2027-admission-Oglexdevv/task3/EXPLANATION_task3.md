# Explanation — Task 3, line by line

Task 3 is the center of the project: the JSON history, the counting rules, and
the summary structure that task 4 serves over HTTP.

---

## 1. What the task asks

`history.json` is a JSON list of plays. For a selected year, produce:

```json
{
  "year": 2026,
  "minutes": 41330,
  "top_artists": [...],
  "top_tracks": [...],
  "minutes_by_month": {"01": 3498, "...": "...", "12": 3720}
}
```

Rules from `TASK.md`:

- Count only music plays, not podcasts.
- Count only plays with `ms_played >= 30000`.
- Sum milliseconds first, then floor-divide by 60,000 for each output figure.
- `top_artists` are ordered by minutes, most first.
- `top_tracks` are ordered by number of counted plays, most first. A track is
  `(track name, artist)`, because the same title can belong to different
  artists.
- `minutes_by_month` always has all twelve keys, `"01"` through `"12"`, with 0
  for a month without counted plays.

The provided 2026 answer is 41,330 minutes, with The Copper Foxes first at 4,208
minutes and Cold Coffee first with 296 plays.

---

## 2. What is in `history.json`

I inspected the file before writing the solution.

| Property | Value |
| --- | --- |
| Top-level type | JSON list |
| Records | 14,772 |
| Fields per record | 15 |
| First timestamp | `2025-12-20T08:53:22Z` |
| Last timestamp | `2027-01-05T21:53:15Z` |
| 2025 records | 611 |
| 2026 records | 13,988 |
| 2027 records | 173 |
| Podcast records | 128 (`track`, `artist`, `album` all `null`; `episode_name` set) |
| Plays under 30,000 ms | 1,026 |
| Exact duplicate records | 0 |
| Distinct artists | 38 |
| Distinct track/artist pairs | 468 |
| Distinct track names | 337 |
| Track names used by more than one artist | many, e.g. `Gentle Echoes` |
| Timestamp format | every record is exactly `YYYY-MM-DDTHH:MM:SSZ` |
| `ms_played` type | every record has a non-negative `int` |
| `conn_country` | all `"AV"` |
| `skipped` | `true`, `false` or `null`; `TASK.md` does not use it as a filter |
| Unicode | `Zoë Mirel`, `Søren Vik`, `Été Sans Fin`, etc. |

Calculated 2026 values:

| Quantity | Value |
| --- | --- |
| Records that count | 12,908 |
| Total counted milliseconds | 2,479,809,138 |
| Total minutes | `2,479,809,138 // 60,000 = 41,330` |
| Sum of the twelve monthly floors | 41,322 |
| 2025 minutes (for comparison) | 1,709 |
| 2027 minutes (for comparison) | 514 |

The difference between 41,330 and 41,322 is not a bug. It is the expected
result of rounding each month separately. See the trace and question 1 below.

---

## 3. Files in `task3/`

| File | What it is | Notes |
| --- | --- | --- |
| `TASK.md` | Original task | Not modified. |
| `history.json` | 14,772-record year history | Not modified. |
| `task3.py` | The solution | Parsing, validation, aggregation, CLI. |
| `test_task3.py` | 42 tests | Handmade history, malformed records, boundaries, ties, CLI, real data. |
| `README.md` | How to run, data findings, assumptions | First person. |
| `EXPLANATION_task3.md` | This document | Learning material. |

---

## 4. Pipeline

```
history.json
   ↓ json.load
list of raw dicts
   ↓ parse_record for every record
list of Play objects
   ↓ filter: year, music, ms >= 30,000
counted plays
   ↓ accumulate
total ms | artist ms | track play counts | month ms
   ↓ sort and floor
JSON summary
```

Validation is eager: every record is checked, including records from other
years. If I filtered before validating, a corrupt record from 2027 would be
ignored, and a broken file could still produce a summary that looks fine.

---

## 5. `task3.py`, function by function

### Module header and constants (lines 1–27)

```python
MS_PER_MINUTE = 60_000
MIN_PLAY_MS = 30_000
DEFAULT_TOP = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
```

| Line | Plain English | Why / what breaks without it |
| --- | --- | --- |
| Module docstring | Shows the exact CLI and the two exclusion rules. | A reader sees the contract before the implementation. |
| `from __future__ import annotations` | Defers type annotations. | Keeps annotations as strings; no runtime dependency on typing names. |
| `argparse` | Parses `history.json`, `--year`, `--top`, `--out`. | Hand-written parsing would be longer and less standard. |
| `json` | Reads the history and writes the summary. | The input and output are JSON; there is no sensible alternative in the standard library. |
| `sys` | Error output and exit behavior. | Needed for `error:` messages on stderr. |
| `dataclass` | Generates `__init__`, `__repr__`, `__eq__` for `Play`. | Without it I would write boilerplate or use a tuple that is easy to confuse. |
| `datetime` | Strict timestamp parsing. | Needed by `strptime`. |
| `Path` | File paths and `write_text`. | Clean handling of the input and `--out` paths. |
| `MS_PER_MINUTE = 60_000` | Number of milliseconds in a minute. | The conversion constant. A wrong value would change every minute figure. |
| `MIN_PLAY_MS = 30_000` | The inclusive threshold: exactly 30 seconds counts. | `TASK.md` says "below 30000" does not count. The name documents the boundary. |
| `DEFAULT_TOP = 5` | Default number of artists/tracks. | `TASK.md` says 5 if `--top` is not given. |
| `TIMESTAMP_FORMAT` | The exact expected format. | Repeating it in errors and parsing would risk inconsistency. |

### `Play` dataclass (lines 30–45)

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

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `@dataclass(frozen=True)` | Creates a small value object automatically and makes instances immutable. | Without `dataclass`, I would write `__init__`, `__repr__`, and equality. Without `frozen=True`, a play could be modified after validation, which makes reasoning harder. |
| Fields | When it happened, how long, track, artist. | Only the fields needed by the summary; extra JSON fields are ignored. |
| `str | None` | A name or `None` for podcasts. | The `None` case is how podcasts are represented. |
| `is_music` property | Music means a track name exists. | Keeps the podcast rule in one place. If it checked the artist instead, it would be equivalent for valid records, but the task defines a podcast by having neither; choosing the track is explicit. |
| No `episode_name` field | Podcasts are excluded entirely. | Storing the episode would not change the summary. |

### `parse_timestamp` (lines 48–66)

```python
if not isinstance(value, str):
    raise ValueError(...)
try:
    return datetime.strptime(value, TIMESTAMP_FORMAT)
except ValueError as exc:
    raise ValueError(
        f"record {record_number}: invalid ts {value!r}; "
        f"expected YYYY-MM-DDTHH:MM:SSZ"
    ) from exc
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `isinstance(value, str)` | `ts` must be text. | Without it, `strptime` would raise a `TypeError` rather than a clear validation error. |
| `strptime` | Parses and validates the exact format, including real calendar dates. | A regex alone would accept `2026-02-31`; `strptime` rejects impossible dates. |
| `from exc` | Keeps the original parse error as the cause. | Useful when debugging; the user-facing message stays concise. |
| No timezone conversion | The format ends in `Z`, and `TASK.md` says the date at the start is the play date. | Converting to another zone could move plays across month or year boundaries, changing the answer. The safe reading is to use the written date. |

### `is_non_empty_string` (lines 69–71)

```python
return isinstance(value, str) and bool(value.strip())
```

This returns true only for a string with at least one non-space character.
`bool("   ".strip())` is `False`, so whitespace-only names are rejected. It is
used for both track and artist so they follow the same rule.

### `parse_record` (lines 74–113)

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

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Dict check | Each JSON element must be an object. | A list or string element would otherwise fail later with a confusing `AttributeError`. |
| `record.get("ts")` | Missing `ts` becomes `None`, which `parse_timestamp` rejects. | Using `record["ts"]` would raise `KeyError` without a record number. |
| Bool check before int check | In Python, `bool` is a subclass of `int`; `True` would otherwise pass as 1 ms. | Rejecting bools prevents a misleading type from being treated as a duration. |
| Negative check | Duration cannot be negative. | A negative play would reduce totals. |
| Names fetched with `.get` | Missing names become `None`. | This is how a podcast is detected. |
| Both `None` → podcast | Returns a `Play` with no track, so it can be validated once and excluded later. | If I raised an error here, valid podcasts would be rejected. If I omitted the names, I could not tell podcasts from malformed rows. |
| Both non-empty strings → music | Returns a normal play. | A name plus a missing artist is malformed, not half a song. |
| Final `raise` | Covers one missing name, wrong types, and empty strings. | Without it, these records could slip into grouping with `None` as a key. |

**Important:** `skipped` is not checked. `TASK.md` says only podcasts and short
plays do not count. A long play with `"skipped": true` still counts in this
implementation. The real file has 2,542 `true` values, so this is not a rare
edge case.

### `load_history` (lines 116–138)

```python
try:
    with path.open("r", encoding="utf-8-sig") as file:
        raw_history = json.load(file)
except json.JSONDecodeError as exc:
    raise ValueError(f"{path}: invalid JSON: {exc}") from exc

if not isinstance(raw_history, list):
    raise ValueError(...)

return [
    parse_record(record, record_number)
    for record_number, record in enumerate(raw_history, start=1)
]
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `encoding="utf-8-sig"` | Reads UTF-8 and transparently accepts an optional BOM at the start. | Normal UTF-8 works; a BOM would otherwise become part of the first JSON token and cause a parse error. |
| Context-managed `json.load` | Reads and decodes the file, closing it afterward. | Without the context manager a failed parse could leak a handle. |
| `JSONDecodeError` wrapper | Adds the file path to the error. | `json`'s own message has a line/column but not always the filename. |
| Top-level list check | The history must be a list of records. | A JSON object could otherwise be iterated as keys and produce strange results. |
| List comprehension with 1-based numbering | Validates every record and gives human-readable record numbers. | A loop would be equivalent; the comprehension makes the one-to-one transformation clear. |

The function returns `list[Play]`, so later code never has to worry about raw
JSON shapes.

### `build_year_summary` (lines 141–207)

Signature:

```python
def build_year_summary(plays: list[Play], year: int, top: int = DEFAULT_TOP)
    -> dict[str, object]:
```

```python
if top < 0:
    raise ValueError("top cannot be negative")

counted = [
    play for play in plays
    if play.played_at.year == year
    and play.is_music
    and play.ms_played >= MIN_PLAY_MS
]
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `top < 0` check | A negative count is meaningless. | Python negative slicing would mean "all but the last N", which is not intended. |
| `year` filter | Keeps only the requested calendar year. | The file contains 2025 and 2027 records; without this, the answer would include them. |
| `is_music` | Drops podcasts. | Podcasts would add huge durations and distort every total. |
| `>= MIN_PLAY_MS` | Keeps 30,000 ms, drops 29,999. | The task's boundary is inclusive. Using `>` would drop exactly 30-second plays. |

```python
total_ms = 0
artist_ms: dict[str, int] = {}
track_plays: dict[tuple[str, str], int] = {}
month_ms = [0] * 12

for play in counted:
    assert play.track is not None and play.artist is not None
    total_ms += play.ms_played
    artist_ms[play.artist] = artist_ms.get(play.artist, 0) + play.ms_played
    track_key = (play.track, play.artist)
    track_plays[track_key] = track_plays.get(track_key, 0) + 1
    month_ms[play.played_at.month - 1] += play.ms_played
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `total_ms` | Grand total in milliseconds. | Avoids summing again later. |
| `artist_ms` | Artist → milliseconds. | Artist minutes are computed from each artist's own milliseconds. |
| `track_plays` | `(track, artist)` → count. | A track is identified by both names. Counting by title alone would merge different artists' songs. |
| `month_ms` | Twelve buckets, index 0 = January. | `month - 1` converts 1-based months to Python's 0-based list. A missing month stays 0. |
| `assert` | Internal sanity check that music plays have names. | It documents the invariant. It is not input validation; `parse_record` already guaranteed it. Running with `python -O` removes the assert, but the rest of the code still works because `is_music` is true. |
| `+= play.ms_played` | Adds raw milliseconds, never minutes. | This is the core of the rounding rule. |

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
| Sort artists | Raw milliseconds descending, name ascending. | Ranking by rounded minutes could misorder artists whose totals fall in the same minute. |
| `[:top]` | Keep the requested number. | `top=0` gives an empty list; `top` larger than the data returns everything. |
| Floor minutes | Convert only after selecting/summing. | If I floored before sorting, the ranking would use rounded values. |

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
| Track sort | Play count descending, then track name, then artist. | Ties need a deterministic order. The artist is the final discriminator because two artists can have the same track title. |
| Output dicts | Exactly the keys required by `TASK.md`. | Extra keys would change the JSON contract. |
| `plays` count | Uses the count, not milliseconds. | The task says top tracks are by number of plays, unlike artists. |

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
| `f"{month:02d}"` | Produces `"01"`, `"02"`, ..., `"12"`. | The required keys are zero-padded strings, not integers. |
| `range(1, 13)` | All twelve months, even if absent. | A month without plays must appear with 0. |
| Floor each month independently | `month_ms[...] // 60_000`. | This is why the monthly sum can differ from the grand total. |
| Return object | The exact JSON-ready structure. | The output is directly serializable by `json.dumps`. |

### `year_argument` (lines 210–218)

```python
try:
    year = int(text)
except ValueError as exc:
    raise argparse.ArgumentTypeError("year must be a whole number") from exc
if not 1 <= year <= 9999:
    raise argparse.ArgumentTypeError("year must be between 1 and 9999")
return year
```

`argparse` calls this for `--year`. `ArgumentTypeError` makes argparse print a
usage error and exit with status 2, which is the conventional status for bad
command-line usage. The 1–9999 range matches four-digit calendar years.
Without the check, `--year -5` or `--year 100000` would be accepted and return
an empty summary, which is less helpful.

### `top_argument` (lines 221–231)

```python
try:
    top = int(text)
except ValueError as exc:
    raise argparse.ArgumentTypeError("top must be a whole number") from exc
if top < 0:
    raise argparse.ArgumentTypeError("top cannot be negative")
return top
```

This accepts zero, which is documented and tested. Zero is a natural "list no
artists/tracks" request. Negative values are rejected because Python's negative
slice would silently mean something else.

### `main` (lines 234–276)

```python
parser.add_argument("history_file", type=Path, ...)
parser.add_argument("--year", required=True, type=year_argument, ...)
parser.add_argument("--top", type=top_argument, default=DEFAULT_TOP, ...)
parser.add_argument("--out", type=Path, ...)
args = parser.parse_args(argv)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Positional `history_file` | The input file is required. | `TASK.md` says the first argument is the history file. |
| `--year` required | There is no default year. | The task says it is required. Guessing a year could produce a misleading result. |
| `--top` default 5 | Uses `DEFAULT_TOP`. | Matches the task. |
| `--out` optional `Path` | Writes to a file when given. | Without it, the JSON goes to stdout. |

```python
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
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `load_history` | Reads and validates the whole file. | Errors happen before any partial output. |
| `build_year_summary` | Computes the answer. | Pure function: no file I/O, easy to test. |
| `ensure_ascii=False` | Writes `Été Sans Fin` rather than `\u00c9...`. | The JSON value is the same, but readable output is nicer and demonstrates UTF-8 handling. |
| `indent=2` | Pretty-prints the JSON. | Spaces do not matter to the task, but readability does. |
| `--out` branch | Writes a newline-terminated UTF-8 file. | Without the newline, some tools show a missing-final-newline warning. |
| `except (OSError, ValueError)` | Catches file errors and validation errors. | Prevents tracebacks for bad input. |
| `return 1` | Data error exit status. | Distinguishes runtime failure from argparse's usage status 2. |

`json.dumps` cannot fail for this summary: all values are strings, ints, lists,
and dicts. The `--out` write can fail with `OSError` (for example a missing
directory), which is caught.

---

## 6. `test_task3.py`, grouped by class

The test file is 588 lines, so this section groups tests by purpose. Every test
method is listed.

### Helpers and data

- `record(...)` builds a minimal history record. `**extra` allows adding
  `episode_name` or `skipped` for specific tests.
- `HAND_RECORDS` is the 11-record history used in the trace below.
- `HAND_SUMMARY` is the exact expected dictionary.
- `write_json_temp(...)` writes JSON to a temporary file (optionally with a BOM)
  and schedules cleanup.

### `ParseRecordTests` (13 tests)

| Tests | What they prove |
| --- | --- |
| `test_parses_music_record`, `test_parses_podcast_record` | Both valid shapes produce the right `Play`. |
| `test_accepts_unicode_names` | Track/artist text is preserved exactly. |
| `test_rejects_timestamp_that_is_not_a_string`, `test_rejects_timestamp_with_wrong_format`, `test_rejects_timestamp_with_milliseconds` | The timestamp contract is strict; offsets/milliseconds are not silently guessed. |
| `test_rejects_negative_ms`, `test_rejects_bool_ms`, `test_rejects_string_ms` | `ms_played` is a non-negative integer, and `True` is not accepted as 1 ms. |
| `test_rejects_track_without_artist`, `test_rejects_artist_without_track`, `test_rejects_empty_strings` | Half-formed music records are malformed. |
| `test_rejects_non_object_record` | Each element must be a JSON object. |

### `LoadHistoryTests` (4 tests)

| Test | What it proves |
| --- | --- |
| `test_loads_a_list` | The happy path returns one `Play` per record. |
| `test_accepts_a_utf8_bom` | `utf-8-sig` handles a BOM. |
| `test_rejects_invalid_json` | Syntax errors become a clear `ValueError`. |
| `test_rejects_non_list_top_level` | A JSON object is not a history. |

### `BuildSummaryTests` (13 tests)

| Test | What it proves |
| --- | --- |
| `test_hand_computed_summary` | The whole 11-record result matches the hand calculation. |
| `test_month_totals_are_rounded_separately` | Total 6 vs monthly sum 5 in the handmade data. |
| `test_top_limit` | `top=2` returns two artists and two tracks. |
| `test_top_zero_gives_empty_lists` | `top=0` is valid and still returns totals/months. |
| `test_negative_top_is_rejected` | Negative top raises. |
| `test_year_without_plays` | Zeros and empty lists, not an error. |
| `test_empty_history` | Empty input gives a zero summary. |
| `test_thirty_seconds_counts_and_one_less_does_not` | Exact 30,000 ms boundary. |
| `test_year_boundaries` | 2025-12-31 and 2027-01-01 excluded; start/end of 2026 included. |
| `test_duplicate_records_count_separately` | Records are plays, not unique rows. |
| `test_ranking_uses_raw_milliseconds` | 119 s beats 61 s even though both display 1 minute. |
| `test_artist_tie_is_broken_by_name` | Equal raw milliseconds → name ascending. |
| `test_track_tie_is_broken_by_name_then_artist` | Equal play counts → track name, then artist. |

### `CommandLineTests` (8 tests)

| Test | What it proves |
| --- | --- |
| `test_writes_the_expected_json_file` | `--out` writes exactly `HAND_SUMMARY`. |
| `test_prints_json_to_stdout_without_out` | No `--out` prints parseable JSON. |
| `test_unicode_is_written_readably` | Output contains `Été`/`Zoë`, not `\u` escapes. |
| `test_missing_year_is_a_usage_error` | Missing `--year` exits 2. |
| `test_negative_top_is_a_usage_error` | Bad `--top` exits 2. |
| `test_invalid_year_is_a_usage_error` | Non-numeric year exits 2. |
| `test_bad_history_file_returns_one` | Invalid JSON exits 1 with `error:`. |
| `test_unwritable_out_path_returns_one` | Missing output directory exits 1. |

### `RealDataTests` (4 tests)

| Test | What it proves |
| --- | --- |
| `test_record_count` | The file has 14,772 records. |
| `test_2026_summary_matches_task` | The entire 2026 JSON equals the exact expected object from `TASK.md`: total, top five artists, top five tracks, all twelve months. |
| `test_month_flooring_is_intentionally_not_the_total` | Both 41,330 and 41,322 are asserted, so nobody "fixes" the expected difference. |
| `test_other_years_are_filtered` | 2025 gives 1,709 minutes and 2027 gives 514, confirming the year filter. |

---

## 7. Trace on the handmade history

This is the data from `HAND_RECORDS`. The `Counted?` column applies the three
rules: year 2026, music, `ms >= 30,000`.

| # | Timestamp | ms | Track / artist | Counted? | Reason if not |
| --- | --- | ---: | --- | --- | --- |
| 1 | 2026-01-01T00:00:00Z | 60,000 | Alpha Song / Alpha | yes | |
| 2 | 2026-01-31T23:59:59Z | 60,000 | Alpha Song / Alpha | yes | |
| 3 | 2026-02-01T00:00:00Z | 30,000 | Beta Song / Beta | yes | exactly at the boundary |
| 4 | 2026-03-01T00:00:00Z | 29,999 | Too Short / Alpha | no | below 30,000 |
| 5 | 2026-04-01T00:00:00Z | 500,000 | null / null (podcast) | no | podcast |
| 6 | 2025-12-31T23:59:59Z | 600,000 | Old Song / Old Artist | no | wrong year |
| 7 | 2027-01-01T00:00:00Z | 600,000 | New Song / New Artist | no | wrong year |
| 8 | 2026-12-31T23:59:59Z | 30,000 | Beta Song / Beta | yes | |
| 9 | 2026-05-01T00:00:00Z | 30,000 | Gamma Song / Gamma | yes | |
| 10 | 2026-05-02T00:00:00Z | 30,000 | Alpha Song / Other Artist | yes | same title, different artist |
| 11 | 2026-06-01T00:00:00Z | 120,000 | Skipped Song / Gamma | yes | `skipped=true` is not a filter |

### Totals

Counted milliseconds:

```
60,000 + 60,000 + 30,000 + 30,000 + 30,000 + 30,000 + 120,000
= 360,000 ms
```

`360,000 // 60,000 = 6` minutes.

### Artists

| Artist | Milliseconds | Minutes | Sort key |
| --- | ---: | ---: | --- |
| Gamma | 30,000 + 120,000 = 150,000 | 2 | `(-150000, "Gamma")` |
| Alpha | 60,000 + 60,000 = 120,000 | 2 | `(-120000, "Alpha")` |
| Beta | 30,000 + 30,000 = 60,000 | 1 | `(-60000, "Beta")` |
| Other Artist | 30,000 | 0 | `(-30000, "Other Artist")` |

Order: Gamma, Alpha, Beta, Other Artist. Gamma and Alpha both display 2
minutes, but Gamma has more milliseconds, so Gamma is first. This is the raw-ms
ranking rule in action.

### Tracks

| Track / artist | Plays | Sort key |
| --- | ---: | --- |
| Alpha Song / Alpha | 2 | `(-2, "Alpha Song", "Alpha")` |
| Beta Song / Beta | 2 | `(-2, "Beta Song", "Beta")` |
| Alpha Song / Other Artist | 1 | `(-1, "Alpha Song", "Other Artist")` |
| Gamma Song / Gamma | 1 | `(-1, "Gamma Song", "Gamma")` |
| Skipped Song / Gamma | 1 | `(-1, "Skipped Song", "Gamma")` |

The single play of `Alpha Song / Other Artist` is a different track identity
from the two plays of `Alpha Song / Alpha`.

### Months

| Month | Milliseconds | Minutes |
| --- | ---: | ---: |
| 01 | 60,000 + 60,000 = 120,000 | 2 |
| 02 | 30,000 | 0 |
| 03 | 0 | 0 |
| 04 | 0 | 0 |
| 05 | 30,000 + 30,000 = 60,000 | 1 |
| 06 | 120,000 | 2 |
| 07 | 0 | 0 |
| 08 | 0 | 0 |
| 09 | 0 | 0 |
| 10 | 0 | 0 |
| 11 | 0 | 0 |
| 12 | 30,000 | 0 |

Monthly floors add to `2 + 0 + 0 + 0 + 1 + 2 + 0 + ... + 0 = 5`, while the grand
total is 6. February and December each had 30,000 ms, which is half a minute
and disappears when rounded separately. This is the same phenomenon as 41,322
vs 41,330 in the real data.

### Final JSON

```json
{
  "year": 2026,
  "minutes": 6,
  "top_artists": [
    {"name": "Gamma", "minutes": 2},
    {"name": "Alpha", "minutes": 2},
    {"name": "Beta", "minutes": 1},
    {"name": "Other Artist", "minutes": 0}
  ],
  "top_tracks": [
    {"name": "Alpha Song", "artist": "Alpha", "plays": 2},
    {"name": "Beta Song", "artist": "Beta", "plays": 2},
    {"name": "Alpha Song", "artist": "Other Artist", "plays": 1},
    {"name": "Gamma Song", "artist": "Gamma", "plays": 1},
    {"name": "Skipped Song", "artist": "Gamma", "plays": 1}
  ],
  "minutes_by_month": {
    "01": 2, "02": 0, "03": 0, "04": 0, "05": 1, "06": 2,
    "07": 0, "08": 0, "09": 0, "10": 0, "11": 0, "12": 0
  }
}
```

---

## 8. Glossary

| Term | Meaning here |
| --- | --- |
| **JSON** | JavaScript Object Notation: objects (`{}`), arrays (`[]`), strings, numbers, booleans, `null`. |
| **`json.load` / `json.dumps`** | Decode JSON from a file / encode a Python object to JSON text. |
| **`JSONDecodeError`** | The exception for malformed JSON; it includes line and column. |
| **Dataclass** | A decorator that generates common methods for a class that mostly stores data. |
| **`frozen=True`** | Makes dataclass instances immutable: assigning a field raises an error. |
| **Property** | A method accessed like an attribute, e.g. `play.is_music`. |
| **Type union (`str | None`)** | The value is either a string or `None`. |
| **`isinstance`** | Runtime type check. |
| **`bool` is a subclass of `int`** | `isinstance(True, int)` is true, which is why the code checks bool first. |
| **`strptime`** | Parses text into a `datetime` using a format string. |
| **ISO 8601 / `Z`** | A date-time format; `Z` means UTC. |
| **List comprehension** | Builds a list from a loop in one expression, e.g. `[f(x) for x in xs]`. |
| **Tuple key** | A tuple used as a dictionary key, e.g. `(track, artist)`. Tuples are hashable if their contents are. |
| **Dictionary accumulator** | `d[key] = d.get(key, 0) + value`. |
| **`assert`** | A debugging check that raises `AssertionError` if false. Not for user input validation. |
| **Floor division** | `//` discards the remainder. |
| **Stable/deterministic order** | The output is the same every run; ties have an explicit rule. |
| **Argparse type function** | A function passed to `type=` that converts and validates one argument. |
| **`ArgumentTypeError`** | The exception argparse turns into a usage message and exit code 2. |
| **UTF-8 BOM** | An optional byte-order mark at the start of some UTF-8 files. `utf-8-sig` consumes it. |
| **`ensure_ascii=False`** | Writes real Unicode characters instead of `\uXXXX` escapes. |
| **`Path.write_text`** | Writes text to a file, creating/truncating it. |
| **O(n)** | Runtime grows linearly with the number of records. |

---

## 9. Design decisions and trade-offs

1. **Validate every record eagerly.** A corrupt 2025 record is reported even
   when I ask for 2026. This is stricter and safer, at the cost of doing work
   on records that will not count. With 14,772 records the cost is negligible.
2. **Strict timestamp format.** I accept exactly `YYYY-MM-DDTHH:MM:SSZ`. The
   task defines that format. A real export with milliseconds or offsets would
   be rejected rather than guessed at; the trade-off is less flexibility.
3. **Rank artists by raw milliseconds.** The output is minutes, but the ranking
   uses the unrounded total. This avoids alphabetical tie-breaks deciding
   between genuinely different listening times.
4. **Floor each artist and each month independently.** This is required by the
   task's wording and explains the 41,322 vs 41,330 difference. I did not
   "correct" the monthly values to force them to sum to the total.
5. **Do not filter `skipped`.** The task lists exactly two exclusions. Adding a
   third would change the expected answer. The real data contains many skipped
   plays, so this decision matters.
6. **Track identity is `(name, artist)`.** The data has many reused titles;
   counting by name alone would merge unrelated songs.
7. **Duplicates count separately.** Each JSON object is one play. I do not
   deduplicate, because the task does not ask for it and the real file has no
   exact duplicates anyway.
8. **`--top 0` is allowed.** It is a coherent request for no lists. Negative
   values are rejected because Python's negative slicing has a different
   meaning.
9. **Readable Unicode output.** `ensure_ascii=False` makes the file pleasant to
   inspect. JSON parsers treat escaped and unescaped forms the same.
10. **Load the whole file.** `json.load` is simple and the file is 6.3 MB. A
    streaming parser would be needed for much larger histories.

---

## 10. Five interview questions and strong answers

### Q1. Why is the sum of `minutes_by_month` 41,322 but the total 41,330?

Because each month is floored separately. Imagine two months with 30,000 ms
each. Individually each is 0 minutes; together they are 60,000 ms, which is 1
minute. The same thing happens twelve times in the real data: the discarded
fractions add up to 8 minutes. `TASK.md` explicitly expects 41,330 for the total
and monthly values like 3,498, so I compute each figure from its own
milliseconds and do not force the monthly values to add up. The test asserts
both numbers so a future change cannot silently "fix" the difference.

### Q2. How do you decide that a record is a podcast, and why not use `episode_name`?

The history uses `null` for both `master_metadata_track_name` and
`master_metadata_album_artist_name` on podcast plays, and the episode name is
set. I treat "both names are null" as the podcast signal. That is exactly the
shape described in `TASK.md`. I do not use `episode_name` alone because a
malformed music record could also have an episode field; the metadata pair is
the stronger structural signal. If only one of the two names is present, I
reject the record as malformed instead of guessing whether it is music.

### Q3. Why rank artists by milliseconds when the output only contains minutes?

The output is lossy. Two artists with 119,000 ms and 61,000 ms both display 1
minute. If I sorted the rounded values, the order between them would be decided
by the name, which is not a listening fact. Sorting by raw milliseconds uses all
the information the file provides. The same principle applies to task 1 and
task 2. The trade-off is that a reader cannot reproduce the exact order from the
JSON alone if two artists show the same minutes; the README documents the rule.

### Q4. How do you handle time zones and year boundaries?

The timestamps are UTC with a trailing `Z`, and `TASK.md` says the date at the
start of the string is the date of the play. I parse the string and use its year
and month directly; I never convert to a local zone. That is why
`2025-12-31T23:59:59Z` is in 2025 and `2026-01-01T00:00:00Z` is in 2026. If the
input had offsets such as `+02:00`, I would have to decide whether "year" means
the written local date or the UTC date after conversion, and I would document
and test that decision. The current strict format avoids the ambiguity.

### Q5. How would you scale this to a much larger history?

The current solution loads the whole JSON array into memory and creates one
`Play` object per record, which is O(n) memory. For a larger file I would use a
streaming JSON parser or a line-delimited format, update the dictionaries as
records arrive, and never keep the full list. The aggregation itself is already
a single pass. Sorting is O(a log a + t log t), where `a` and `t` are distinct
artists and tracks; those are much smaller than `n`. If `a` or `t` were also
huge, I could keep bounded heaps for the top `k`. I would also consider storing
precomputed per-year summaries, but that would make `--top` and new years less
flexible unless I stored enough aggregates.

---

## 11. Questions to test yourself

1. Why does the 2026 file count 13,988 records in the year but only 12,908 in
   the summary?
2. What exactly happens to a 29,999 ms play? What about exactly 30,000 ms?
3. Why is `Cold Coffee` identified together with `The Copper Foxes`?
4. Why can two artists show the same minutes but appear in a different order
   than alphabetical?
5. Where would you change the code to count `skipped` plays differently, and
   what would that do to the expected answer?

If you can answer these, you can explain task 3.
