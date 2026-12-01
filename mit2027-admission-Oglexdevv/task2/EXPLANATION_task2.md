# Explanation — Task 2, line by line

This is the teaching document for task 2. Task 2 reuses the input format from
task 1 but changes the output from one artist to the top five.

---

## 1. What the task asks

Input: the same `plays.txt` as task 1, one play per line
(`timestamp | artist | track | seconds`).

Output: the five artists with the most seconds, most-listened first, with each
artist's whole minutes rounded down:

```
Top 5 artists:
1. Velvet Arcade: 125 min
2. Cleo Wren: 56 min
3. Lumi Starling: 42 min
4. The Copper Foxes: 35 min
5. Aurelio Banks: 30 min
```

The important rule is again: sum seconds first, then floor-divide by 60 for
display. The ranking itself uses seconds, not the displayed minutes.

---

## 2. Files in `task2/`

| File | What it is | Notes |
| --- | --- | --- |
| `TASK.md` | The original task | Not modified. |
| `plays.txt` | The same 217-line week as task 1 | Byte-identical; I checked the hashes. |
| `task2.py` | My solution | Self-contained, does not import task 1. |
| `test_task2.py` | 16 tests | Hand-made six-artist file, ties, rounding, empty input, real data, exact output. |
| `README.md` | How to run and design notes | First person. |
| `EXPLANATION_task2.md` | This document | Learning material. |

Why duplicate the parser instead of importing `../task1/task1.py`? Because each
task folder should be runnable on its own. An import across sibling folders is
fragile if a reviewer downloads only one folder or runs from another directory.
The duplication is small and both copies are tested.

---

## 3. Pipeline

```
read and validate lines
        ↓
dictionary: artist → seconds
        ↓
sort all artists by (-seconds, name)
        ↓
slice the first 5
        ↓
floor seconds / 60 for display
        ↓
number the lines 1..5
```

---

## 4. `task2.py`, function by function

### Module header and constants (lines 1–20)

```python
SECONDS_PER_MINUTE = 60
TOP_ARTIST_COUNT = 5
```

| Line | Plain English | Why / what breaks without it |
| --- | --- | --- |
| Module docstring | States the input format and the ranking rule. | A reader knows immediately how this differs from task 1. |
| `from __future__ import annotations` | Defers type annotations. | Same reason as task 1: keeps annotations lightweight and future-proof. |
| `argparse`, `sys`, `datetime`, `Path` imports | CLI, error stream, timestamp validation, paths. | Each is used; removing one would break the corresponding feature. |
| `SECONDS_PER_MINUTE = 60` | The conversion constant. | Avoids a magic number and makes the unit explicit. |
| `TOP_ARTIST_COUNT = 5` | The task's fixed number of artists. | `TASK.md` says five. A named constant documents that this is a product rule, not an arbitrary slice. |

### `parse_play_line` (lines 23–65)

This is identical in behavior to task 1:

```python
parts = line.split(" | ")
if len(parts) != 4:
    raise ValueError(...)
timestamp_text, artist, track, seconds_text = parts
datetime.strptime(timestamp_text, "%Y-%m-%d %H:%M")
if not artist.strip(): ...
if not track.strip(): ...
seconds = int(seconds_text)
if seconds < 0: ...
return artist, track, seconds
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `split(" | ")` + field-count check | Requires exactly four fields. | A different separator would break names with spaces; no count check would allow malformed rows. |
| `datetime.strptime` | Validates the date/time shape and real calendar values. | The date is not used for ranking, but validation catches corrupted input. |
| Empty-name checks | Reject whitespace-only artist/track. | Otherwise a blank artist could appear in the ranking. |
| `int` + negative check | Converts whole seconds and rejects impossible durations. | Negative seconds would corrupt sums; text would crash later with a less clear error. |
| Return tuple | `(artist, track, seconds)`. | The track is validated but not used for grouping. |

### `read_plays` (lines 68–77)

```python
plays = []
with path.open("r", encoding="utf-8") as file:
    for line_number, raw_line in enumerate(file, start=1):
        line = raw_line.rstrip("\n")
        if not line.strip():
            raise ValueError(f"line {line_number}: blank line is not a play")
        plays.append(parse_play_line(line, line_number))
return plays
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Context-managed UTF-8 open | Reads the file and closes it reliably. | Platform-default encoding could corrupt `Zoë`; no context manager could leak a handle. |
| 1-based `enumerate` | Human-readable line numbers. | Errors would point to line 0 for the first line. |
| Blank-line error | A blank line is not a play. | Silently skipping could hide an accidental edit. |
| Append parsed tuple | Validates once, then keeps simple data. | Parsing later would duplicate error handling. |

### `artist_seconds` (lines 80–85)

```python
totals = {}
for artist, _track, seconds in plays:
    totals[artist] = totals.get(artist, 0) + seconds
return totals
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Empty dictionary | Artist → total seconds. | O(1) average update per play. |
| `.get(artist, 0)` | New artists start at zero. | Without the default, the first play of every artist raises `KeyError`. |
| `+ seconds` | Adds the raw duration. | If this added `seconds // 60`, small plays would be lost before ranking. |

### `top_artists` (lines 88–100)

```python
if limit < 0:
    raise ValueError("limit cannot be negative")
ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
return ordered[:limit]
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `limit < 0` check | A negative number of artists is meaningless. | Slicing with a negative limit would mean "all but the last N", which is not what a caller expects. |
| `sorted(..., key=lambda item: (-item[1], item[0]))` | Larger seconds first; equal seconds by name. | `reverse=True` alone would also reverse the names, making ties descending by name. The tuple key makes the two rules independent. |
| `[:limit]` | Take the first `limit` items. | If `limit > len`, Python safely returns everything; no special case needed. |
| Empty input | `sorted([])` is `[]`; slicing is `[]`. | An empty week returns no rows instead of crashing. |

Why a limit parameter if the task fixes five? It makes the function testable
with 0, 1, or 2, and it documents the general operation. The CLI still uses the
constant 5.

### `format_report` (lines 103–116)

```python
lines = [f"Top {limit} artists:"]
for rank, (artist, seconds) in enumerate(top_artists(totals, limit), start=1):
    lines.append(f"{rank}. {artist}: {seconds // SECONDS_PER_MINUTE} min")
return "\n".join(lines)
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Header list | The output starts with `Top 5 artists:`. | `TASK.md` requires that exact header for the provided file. |
| `enumerate(..., start=1)` | Numbering starts at 1. | Python indexes start at 0; output must not show `0.`. |
| Unpacking `(artist, seconds)` | Gives names to the pair. | Readable and avoids `pair[0]`/`pair[1]`. |
| `seconds // 60` | Each artist's displayed minutes are floored from that artist's seconds. | Using the grand total or rounding first would be wrong. |
| `"\n".join(lines)` | One string with line breaks; `print` adds the final newline. | Exact output is easier to test than many separate `print` calls. |
| Fewer than five | The loop simply ends; header remains. | The task does not specify small inputs. Listing what exists is more useful than padding or crashing. |
| Empty | Header only. | Consistent with the "fewer than five" behavior. |

### `main` (lines 119–143)

```python
parser = argparse.ArgumentParser(...)
parser.add_argument("plays_file", nargs="?", type=Path, ...)
args = parser.parse_args(argv)
path = args.plays_file or Path(__file__).resolve().with_name("plays.txt")
try:
    plays = read_plays(path)
except (OSError, ValueError) as exc:
    print(f"error: {exc}", file=sys.stderr)
    return 1
print(format_report(artist_seconds(plays)))
return 0
```

| Group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Optional positional path | `python task2.py` or `python task2.py other.txt`. | Flexibility without a required argument. |
| Script-relative default | Finds `plays.txt` next to the script. | Works from `task2/` or the repository root. |
| Error catch and `return 1` | Missing file/bad line becomes a clean error and failure status. | Without it, users see a traceback and scripts cannot detect failure. |
| `print(format_report(...))` | Runs the whole pipeline and prints it. | One call site makes the flow easy to follow. |
| `raise SystemExit(main())` | Converts the return code to a process exit code. | Standard CLI behavior; the `__main__` guard allows imports in tests. |

---

## 5. `test_task2.py`, grouped by class

### Test data

```
B 150
A 100
A 80
C 120
D 60
E 60
F 30
```

Totals: A 180, B 150, C 120, D 60, E 60, F 30.
Top five: A, B, C, D, E. F is deliberately sixth.

### `ParsePlayLineTests`

| Test | What it checks |
| --- | --- |
| `test_parses_a_valid_line` | Happy path. |
| `test_accepts_unicode_names` | Unicode survives. |
| `test_rejects_wrong_number_of_fields` | Structural errors are caught. |
| `test_rejects_invalid_timestamp` | Impossible dates are caught. |
| `test_rejects_negative_seconds` | Negative duration is caught. |
| `test_rejects_non_integer_seconds` | Non-whole seconds are caught. |

### `AggregationTests`

| Test | What it checks | Why it matters |
| --- | --- | --- |
| `test_hand_computed_totals` | The dictionary has the six exact totals. | Tests accumulation independently of ranking. |
| `test_hand_computed_report` | Exact five numbered lines. | Tests sorting, slicing, flooring, numbering, and formatting together. |
| `test_ranking_uses_seconds_not_rounded_minutes` | `Alpha` 61 s vs `Zulu` 119 s: Zulu first. | If I sorted by displayed minutes and then name, Alpha would wrongly be first. |
| `test_tie_in_seconds_is_broken_by_name` | `Zed` and `Ada` both 150: Ada first. | Documents the tie rule. |
| `test_fewer_than_five_artists` | One artist gives header plus one row. | Covers small input without padding. |
| `test_empty_history` | `[]` gives `[]` and header only. | Empty week is handled. |
| `test_limit_zero` | `top_artists(..., 0)` is `[]`. | Boundary of slicing. |
| `test_negative_limit_is_rejected` | Negative limit raises. | Prevents surprising Python negative-slice behavior. |

### `RealDataTests`

| Test | What it checks |
| --- | --- |
| `test_real_file_exact_output` | The exact five lines from `TASK.md`. |
| `test_real_file_rank_order_is_correct` | The seconds behind the top ten are non-increasing. |

The second test is a sanity check that does not hardcode the answer: it
recomputes the totals and verifies the ordering property.

---

## 6. Trace on the six-artist file

Input lines (seconds only shown):

```
B 150, A 100, A 80, C 120, D 60, E 60, F 30
```

Accumulation:

| Step | Artist | Seconds | Totals |
| --- | --- | --- | --- |
| 1 | B | 150 | B=150 |
| 2 | A | 100 | B=150, A=100 |
| 3 | A | 80 | B=150, A=180 |
| 4 | C | 120 | A=180, B=150, C=120 |
| 5 | D | 60 | A=180, B=150, C=120, D=60 |
| 6 | E | 60 | ..., E=60 |
| 7 | F | 30 | ..., F=30 |

Sort keys:

| Artist | Seconds | Key |
| --- | --- | --- |
| A | 180 | `(-180, "Artist A")` |
| B | 150 | `(-150, "Artist B")` |
| C | 120 | `(-120, "Artist C")` |
| D | 60 | `(-60, "Artist D")` |
| E | 60 | `(-60, "Artist E")` |
| F | 30 | `(-30, "Artist F")` |

Order: A, B, C, D, E, F. Slice `[:5]`: A, B, C, D, E.
Minutes: A 3, B 2, C 2, D 1, E 1.

Output:

```
Top 5 artists:
1. Artist A: 3 min
2. Artist B: 2 min
3. Artist C: 2 min
4. Artist D: 1 min
5. Artist E: 1 min
```

Notice that D and E both show 1 minute. Their seconds are equal, so the name
decides. If D had 61 seconds and E had 119 seconds, E would come first even
though both display 1 minute.

---

## 7. Glossary additions

| Term | Meaning here |
| --- | --- |
| **Slicing** | `items[:5]` creates a new list with the first five elements. |
| **`enumerate(iterable, start=1)`** | Yields `(1, first)`, `(2, second)`, ... without a manual counter. |
| **Descending sort via negation** | Sorting `-seconds` ascending is the same as sorting `seconds` descending. |
| **Lexicographic tuple comparison** | Python compares tuples left to right: first the negative seconds, then the name. |
| **Limit** | The maximum number of items to return. `[:limit]` handles limits larger than the data. |
| **Non-increasing** | Each value is less than or equal to the previous one; used in the real-data ordering test. |
| **Header-only output** | A report with the title but no rows, used for an empty history. |

The rest of the vocabulary (UTF-8, context manager, tuple, dictionary,
`lambda`, floor division, f-string, exception, argparse, `Path`, exit code) is
explained in `task1/EXPLANATION_task1.md` and applies unchanged.

---

## 8. Design decisions and trade-offs

1. **Ranking by seconds.** The displayed minutes are lossy. Ranking by seconds
   is consistent with "listened to most" and with task 1.
2. **Explicit tie rule.** The task does not say what to do when two artists have
   the same total. Name ascending is deterministic and easy to explain.
3. **Sort all artists, then slice.** With 38 artists this is trivial. A heap
   would be asymptotically better for millions of artists but adds complexity
   for no real benefit here.
4. **Fixed five in the CLI, flexible function.** The public behavior matches the
   task, while tests can exercise limits of 0, 1, and 2.
5. **Header remains "Top 5" with fewer artists.** The report is still the "top
   5" report; it simply has fewer entries. This avoids a misleading "Top 2"
   when the input is truncated by a bug.
6. **Strict input validation.** Same trade-off as task 1: clear errors instead
   of silent data loss.
7. **Duplicated parser.** Self-contained folders are more important here than
   avoiding a small amount of duplication.

---

## 9. Five interview questions and strong answers

### Q1. Why sort by seconds and not by the minutes you print?

Because two different totals can print as the same number of minutes. Suppose
Alpha has 61 seconds and Zulu has 119 seconds. Both display as 1 minute. If I
sort by `(minutes, name)`, Alpha wins. But Zulu was actually listened to almost
twice as long. Sorting by seconds gives Zulu the higher rank, which is the
truthful interpretation of "most listened".

### Q2. Why not use `heapq.nlargest(5, ...)`?

It would be a good choice if there were a very large number of artists, because
it avoids sorting all of them. Here there are 38 artists, so `sorted` is
simpler, more readable, and fast enough. The trade-off is O(a log a) instead of
O(a log 5), which is irrelevant at this scale. I would switch if profiling
showed sorting was a bottleneck.

### Q3. What does `key=lambda item: (-item[1], item[0])` do, exactly?

`sorted` calls the key function once per `(artist, seconds)` pair. It returns a
tuple. Python compares tuples element by element. The first element is the
negative seconds, so a larger number of seconds becomes a smaller (earlier)
value. If the seconds are equal, it compares the artist name ascending. This
gives descending seconds with a deterministic alphabetical tie-break in one
expression.

### Q4. How do you handle an empty file or fewer than five artists?

`artist_seconds([])` returns `{}`. `sorted({}.items())` returns `[]`.
`[:5]` on an empty list is `[]`, so the loop prints nothing after the header. If
there are two artists, the slice returns both, and the loop prints two rows.
The program never pads with fake artists and never crashes on an empty valid
file. The chosen behavior is documented and tested.

### Q5. Where could a rounding bug hide in this program?

There are two places: accumulation and display. If `artist_seconds` stored
`seconds // 60`, then three 59-second plays by one artist would become 0
minutes instead of 2. If the report rounded instead of flooring, 150 seconds
would become 3 minutes instead of 2. The tests target both: the parser and
accumulator keep raw seconds, and `format_report` uses `//`. The handmade file
has totals of 359 and 179 seconds specifically to expose these mistakes.

---

## 10. Questions to test yourself

1. With six artists, why is Artist F omitted, and what would `limit=6` print?
2. If Artist D had 61 seconds and Artist E had 119 seconds, who would be first?
3. What is the difference between `sorted(..., reverse=True)` and the key used
   here?
4. What does `[:5]` do when there are only two artists?
5. Why does the program still print the header for an empty file?

If you can answer these, you can explain task 2.
