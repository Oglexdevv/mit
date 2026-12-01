# Task 3 — My year in music

## The problem in my words

`history.json` is a JSON list with one record per play from the Arvenia music
service. I have to summarise one chosen year and write JSON with:

- total whole minutes listened,
- the top artists by minutes,
- the top tracks by number of plays,
- minutes for each of the twelve months.

A play counts only when it is a music track and `ms_played` is at least 30,000
milliseconds. Podcasts do not count. Milliseconds are summed first and each
final figure is converted to whole minutes by rounding down. For 2026 the
required totals are 41,330 minutes.

## How to run

From this folder:

```bash
cd task3
python task3.py history.json --year 2026 --top 5 --out year.json
```

Without `--out`, the JSON is printed to the screen:

```bash
python task3.py history.json --year 2026 --top 5
```

- `history.json` is the first argument and is required.
- `--year` is required.
- `--top` defaults to 5 and must be zero or greater.
- `--out` is optional.

Example output (shortened):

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

The real output contains all twelve months and the requested number of artists
and tracks. Unicode names are written as UTF-8 characters (`Été Sans Fin`), not
escaped, so the file stays readable; the JSON value is the same either way.

## How to run the tests

```bash
cd task3
python -m unittest -v test_task3.py
```

There are 42 tests. They use a small handmade history whose answer I calculated
by hand, malformed records, year-boundary plays, ties, Unicode, empty input and
the command line. The real-data test compares the whole 2026 result with the
exact JSON in `TASK.md`.

## What I found in the data before writing code

- 14,772 records, from `2025-12-20T08:53:22Z` to `2027-01-05T21:53:15Z`.
- 13,988 records are in 2026, but 611 are from 2025 and 173 from 2027. A
  program that forgets to filter by year is wrong.
- 128 records are podcasts: `master_metadata_track_name`,
  `master_metadata_album_artist_name` and the album are all `null`, while
  `episode_name` is set.
- 1,026 plays are shorter than 30 seconds. Exactly 30,000 ms counts.
- There are no duplicate records and no exact duplicate timestamps in this
  file, but duplicates would still count as separate plays because each record
  is one play.
- Some track names are used by several different artists (for example
  `Gentle Echoes`), so a track must be identified by `(name, artist)`, not by
  name alone.
- `skipped` is sometimes `true` and sometimes `null`, but `TASK.md` says only
  podcasts and short plays are excluded, so I do not exclude skipped plays.
- Names contain Unicode (`Zoë Mirel`, `Søren Vik`, `Été Sans Fin`). The file is
  read and written as UTF-8 (a UTF-8 BOM is accepted too).
- Every timestamp in this file has the exact form
  `YYYY-MM-DDTHH:MM:SSZ`, and every `ms_played` is a non-negative integer.
- The sum of the twelve monthly minute counts is 41,322, not the total 41,330.
  This is expected: each month is rounded down separately, so a fraction of a
  minute is discarded twelve times. I check both numbers in the tests instead
  of "fixing" the difference.

## Approach and why

1. **Validate every record once.** `load_history` reads the list and
   `parse_record` turns each record into a small frozen `Play` object. A record
   must have a valid `ts`, a non-negative integer `ms_played`, and either both
   a non-empty track and artist or both `null` for a podcast. Bad data raises a
   `ValueError` naming the record, instead of being skipped silently.
2. **Filter, then aggregate.** I keep only plays whose parsed year equals
   `--year`, that are music, and whose duration is at least 30,000 ms. I use the
   year from the timestamp, not from any other field. Since the format is UTC
   with a trailing `Z`, the date at the start of the string is the play date, as
   `TASK.md` says; no conversion is needed.
3. **Sum milliseconds in dictionaries.** `artist_ms` maps an artist to
   milliseconds, `track_plays` maps `(track, artist)` to a play count, and a
   twelve-element list holds milliseconds per month. Summing before dividing
   is required by the task.
4. **Round only when building the output.** Every minute value is
   `milliseconds // 60_000`. Artists and months each use their own millisecond
   total, which is why their floored values do not necessarily add up to the
   floored grand total.
5. **Sort deterministically.** Artists are ordered by milliseconds descending,
   then name ascending. Tracks are ordered by play count descending, then track
   name ascending, then artist ascending. `TASK.md` does not define ties, so I
   documented and tested this rule.
6. **Write JSON with `json.dumps(..., ensure_ascii=False, indent=2)`.** `--out`
   writes the same text to a file with a final newline; without `--out` it is
   printed.

I considered using `collections.Counter`, which would make the counting lines
slightly shorter. I used plain dictionaries with `.get()` because the logic is
still simple and the code makes the "sum milliseconds" step explicit. I also
considered grouping sorted plays with `itertools.groupby`, but that requires
sorting first and is less direct than a dictionary.

## Ranking decision

The task says "artists by minutes". I rank by the raw millisecond total and
only round for display. If I ranked by the rounded minutes, two artists whose
real totals are 119,000 ms and 61,000 ms would both show 1 minute, and the
alphabetical tie-break could put the artist with less listening time first.
Ranking by the real total is the more faithful interpretation of "most
listened". The same rule applies to task 1 and task 2.

## Assumptions and decisions

- **Time zone:** the timestamp ends in `Z` and `TASK.md` says the date at its
  start is the date of the play. I use that date directly and never convert to
  another time zone.
- **Timestamp format:** I accept exactly `YYYY-MM-DDTHH:MM:SSZ`. A timestamp
  with milliseconds or an offset is rejected with a clear error rather than
  guessed at.
- **Podcast detection:** a record is a podcast exactly when both the track and
  artist fields are `null`. A record with only one of them, or with an empty
  string, is malformed.
- **Short plays:** `ms_played >= 30_000` counts; `29_999` does not. The limit is
  inclusive, following "below 30000".
- **Skipped plays:** not excluded, because `TASK.md` lists only two kinds of
  plays that do not count.
- **Missing year data:** a year with no plays produces zeros and empty lists,
  not an error.
- **Empty history:** an empty JSON list is valid and produces the same zero
  summary.
- **Top value:** zero is allowed and produces empty lists. Negative values are a
  usage error. Values larger than the number of artists or tracks simply return
  everything available.
- **Output file:** if `--out` points into a folder that does not exist, the
  program prints an error and exits with status 1; it does not create folders.
- **No hardcoded answers:** the expected values appear only in tests, never in
  the program.

## Edge cases covered by tests

- The exact 30,000 ms boundary, and 29,999 ms just below it.
- Plays on 2025-12-31 and 2027-01-01 that must be excluded from 2026, and plays
  at the very start and end of 2026 that must be included.
- A podcast longer than 30 seconds that must still be excluded.
- A long `skipped: true` play that must still count.
- Duplicate records, which count as two plays.
- Two artists with the same raw milliseconds (tie by name).
- Two artists with different raw milliseconds but the same displayed minutes
  (the larger raw total wins).
- Two tracks with the same play count (tie by track name, then artist).
- The same track name by two different artists.
- A month with 30,000 ms, which displays as 0 minutes even though the year
  total includes it.
- Empty history, a year with no plays, `--top 0`, a negative `--top`, an
  invalid year, missing `--year`, invalid JSON, a non-list top level, malformed
  records, a missing file and an unwritable output path.
- Unicode names in input and output.
- The real data: exactly 41,330 minutes, the exact top five artists and tracks,
  all twelve month values, and 14,772 records.

## Complexity

Let `n` be the number of records, `a` the number of artists and `t` the number
of distinct tracks. Reading and validation is `O(n)`. Aggregation is `O(n)`.
Sorting is `O(a log a + t log t)`. Slicing the top `k` is `O(k)`. Space is
`O(n + a + t)` because I keep every parsed play; with 14,772 records this is
small. If files became much larger, I could stream the JSON with a library or
process records one at a time and keep only the aggregates; the standard
`json` module loads the whole document, so that would need a different parser.

## Limitations and possible improvements

- The whole JSON file is loaded into memory. That is fine for a year of
  listening (6.3 MB here), but not for an arbitrarily large upload.
- The validator is strict about the timestamp format from `TASK.md`. A real
  export with milliseconds or offsets would need an explicit parser decision
  and tests.
- A record whose track exists but whose artist is missing is rejected. If the
  service ever emitted such records, the rule would need revisiting.
- `--out` overwrites an existing file without asking and creates a partial file
  if the disk fills during writing. An atomic write with a temporary file and
  `os.replace` would be a sensible improvement; I use that technique in task 4.
- The program does not create a top-N list longer than the available data; that
  is intentional, but the JSON schema does not say how many items to expect.
- There is no HTML output in this task; that is the job of task 4.
