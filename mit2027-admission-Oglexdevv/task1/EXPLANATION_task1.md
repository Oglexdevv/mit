# Explanation — Task 1, line by line

This document is for learning and for interview preparation. It explains the
task, every file, every function, the important lines, a trace with real
numbers, the vocabulary, the design decisions, and five questions an
interviewer might ask.

---

## 1. What the task asks

Input: `plays.txt`, one play per line:

```
2026-03-09 16:30 | Kite Theory | Stringless | 195
```

The fields are `timestamp | artist | track | seconds`.

Output:

```
Minutes listened: 645
Top artist: Velvet Arcade, 125 min
```

Rules:

- Add all seconds first.
- Convert to whole minutes by rounding down (`// 60`).
- The top artist is the artist with the most seconds; their minutes are also
  rounded down.

The provided file has 217 lines, 38,753 seconds, and Velvet Arcade has 7,505
seconds, which is 125 minutes.

---

## 2. Every file in `task1/`

| File | What it is | What I should know about it |
| --- | --- | --- |
| `TASK.md` | The original problem statement | I did not modify it. It fixes the input format and the exact output. |
| `plays.txt` | The provided one-week history | 217 well-formed lines. It is data, not code; I did not modify it. |
| `task1.py` | My solution | Reads, validates, sums, sorts, prints. |
| `test_task1.py` | My tests | 18 tests: hand-made data, edge cases, real data, exact output. |
| `README.md` | How to run and why I solved it this way | Written in first person. |
| `EXPLANATION_task1.md` | This teaching document | Not part of the runtime. |

`task2/plays.txt` is byte-identical to `task1/plays.txt`; I checked the SHA-256
hashes. Task 2 deliberately starts from the same week.

---

## 3. The shape of the solution

```
read lines
   ↓
parse + validate each line
   ↓
dictionary: artist → total seconds
   ↓
sort by (-seconds, name)
   ↓
floor division by 60
   ↓
print two lines
```

The key design choice is that **seconds are the source of truth**. Minutes are
only a display format. That avoids rounding errors accumulating.

---

## 4. `task1.py`, function by function

### Module header (lines 1–19)

```python
#!/usr/bin/env python3
"""Task 1: ..."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

SECONDS_PER_MINUTE = 60
```

| Lines | Plain English | Why it is there / what breaks without it |
| --- | --- | --- |
| `#!/usr/bin/env python3` | Tells Unix-like systems which interpreter to use if the file is executed directly. | On Windows it is ignored. Removing it does not hurt `python task1.py`, but it helps portability. |
| Module docstring | Describes the input format and the two output lines. | Documentation for a reader opening the file. It does not affect execution. |
| `from __future__ import annotations` | Stores type annotations as strings instead of evaluating them when the module loads. | With Python 3.10+ the code works without it, but it keeps the annotations future-proof and avoids importing names only for typing. |
| `import argparse` | Standard-library command-line parser. | Without it I would have to parse `sys.argv` by hand and write my own `--help`. |
| `import sys` | Gives access to `sys.stderr` and process behavior. | Used to print errors to the error stream. |
| `from datetime import datetime` | Used to validate the timestamp with `strptime`. | Removing it means malformed dates would go unnoticed. |
| `from pathlib import Path` | Object-oriented file paths. | `Path(__file__).resolve().with_name("plays.txt")` builds the default path; without it I would do string path surgery. |
| `SECONDS_PER_MINUTE = 60` | Named constant for the conversion. | If I wrote `60` in several places, changing the unit would be error-prone. The name explains the number. |

### `parse_play_line` (lines 22–66)

Signature:

```python
def parse_play_line(line: str, line_number: int) -> tuple[str, str, int]:
```

It returns `(artist, track, seconds)`. `line_number` is not used in the result;
it exists so an error can say which line is bad.

```python
parts = line.split(" | ")
if len(parts) != 4:
    raise ValueError(
        f"line {line_number}: expected 4 fields separated by ' | ', "
        f"found {len(parts)}"
    )
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `line.split(" | ")` | Cuts the line at the exact separator: space, vertical bar, space. | The format is defined with spaces around the bar. Splitting on `"|"` would leave leading/trailing spaces on names. Splitting on every space would destroy artist names such as `The Copper Foxes`. |
| `if len(parts) != 4` | A valid play must produce exactly four pieces. | Without this, unpacking into four variables would raise a less helpful `ValueError`, or extra fields could be silently ignored. |
| `raise ValueError(...)` | Stops immediately and explains the line and the field count. | A silent skip would change totals without telling anyone. |

```python
timestamp_text, artist, track, seconds_text = parts

try:
    datetime.strptime(timestamp_text, "%Y-%m-%d %H:%M")
except ValueError as exc:
    raise ValueError(
        f"line {line_number}: invalid timestamp {timestamp_text!r}; "
        f"expected YYYY-MM-DD HH:MM"
    ) from exc
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Tuple unpacking | Gives each field a descriptive name. | It is much clearer than `parts[0]`, `parts[1]`, etc. |
| `datetime.strptime(...)` | Checks that the timestamp is a real date and time in the required format. | The totals do not use the date, but validation catches corrupted rows. If removed, a line with `"hello"` in the date field would still add seconds. |
| `except ValueError ... from exc` | Converts the low-level parse error into a message with the line number. | `from exc` preserves the original cause for debugging. Without the wrapper the message would not identify the row. |

```python
if not artist.strip():
    raise ValueError(f"line {line_number}: artist is empty")
if not track.strip():
    raise ValueError(f"line {line_number}: track is empty")
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `.strip()` inside the condition | Treats a field containing only spaces as empty. | The stored name keeps its original characters; this is only a validation check. Without it, `"   "` would become a real artist and pollute the ranking. |
| Separate artist/track checks | Gives a precise error. | If one check covered both, the message would not say which field is wrong. |

```python
try:
    seconds = int(seconds_text)
except ValueError as exc:
    raise ValueError(
        f"line {line_number}: seconds must be a whole number, "
        f"got {seconds_text!r}"
    ) from exc

if seconds < 0:
    raise ValueError(
        f"line {line_number}: seconds cannot be negative, got {seconds}"
    )

return artist, track, seconds
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `int(seconds_text)` | Converts the text to an integer. `int` accepts surrounding whitespace and an optional sign. | If the field is `"19.5"` or `"many"`, `int` raises `ValueError`; the wrapper names the line. Without the conversion the rest of the program would compare strings. |
| Negative check | A play cannot have negative duration. | A negative value would reduce the total and could make an artist's minutes negative. Rejecting it is safer than guessing. |
| `return ...` | Returns a simple tuple. | A tuple is enough here; no class is needed because task 1 only needs three values. |

### `read_plays` (lines 69–82)

```python
plays: list[tuple[str, str, int]] = []
with path.open("r", encoding="utf-8") as file:
    for line_number, raw_line in enumerate(file, start=1):
        line = raw_line.rstrip("\n")
        if not line.strip():
            raise ValueError(f"line {line_number}: blank line is not a play")
        plays.append(parse_play_line(line, line_number))
return plays
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| Annotated empty list | Will hold one tuple per valid play. | Gives the reader and type checker the element type. |
| `with path.open(...) as file` | Opens the file and guarantees it is closed, even if parsing fails. | Without a context manager, an exception could leave the file handle open. |
| `encoding="utf-8"` | Reads Unicode names correctly (`Zoë`, `Été`). | The default encoding is platform-dependent on some systems; UTF-8 is the file's encoding. |
| `enumerate(..., start=1)` | Counts lines from 1, matching how humans and editors number lines. | Without `start=1`, the first error would say "line 0", which is confusing. |
| `rstrip("\n")` | Removes the line ending but no other characters. | `split(" | ")` works even with a trailing newline on the seconds field because `int` tolerates it, but removing it makes the field exact. |
| `if not line.strip()` | Rejects blank lines. | A blank line is not a play. Skipping it would be a silent decision that could hide an editing mistake. |
| `plays.append(parse_play_line(...))` | Validates and stores each play. | If parsing were done later, the program would have to keep raw lines and handle errors in two places. |

### `artist_seconds` (lines 85–90)

```python
totals: dict[str, int] = {}
for artist, _track, seconds in plays:
    totals[artist] = totals.get(artist, 0) + seconds
return totals
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `totals = {}` | Empty dictionary: artist name → total seconds. | A dictionary gives O(1) average lookup/update per play. |
| `for artist, _track, seconds in plays` | Unpacks each tuple. The underscore says "I deliberately do not use the track here." | The track was already validated; task 1 does not group by it. |
| `totals.get(artist, 0) + seconds` | If the artist is new, start at 0; otherwise add to the existing total. | This is the whole accumulation step. If I stored minutes here, every play would be rounded before adding and the total could be too low. |
| `return totals` | Hands the dictionary to the ranking function. | Keeping accumulation and ranking separate makes each function easy to test. |

Why not `collections.Counter`? It would work (`Counter()` and `+=`), but the
plain dictionary makes the "seconds, not minutes" decision visible and avoids
an extra import. With 217 plays the difference is irrelevant.

### `top_artist` (lines 93–102)

```python
if not totals:
    return None
return sorted(totals.items(), key=lambda item: (-item[1], item[0]))[0]
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `if not totals: return None` | An empty dictionary is falsy; there is no winner. | Without it, `[0]` would raise `IndexError` on an empty week. Returning `None` lets the report say "none". |
| `totals.items()` | Produces `(artist, seconds)` pairs. | We need both the name and the number. |
| `key=lambda item: (-item[1], item[0])` | Sort by negative seconds (so larger totals come first), then by name ascending. | Python sorts ascending. Negating the number is a common way to get descending order without `reverse=True`, while still keeping the name ascending. If the name part is removed, ties depend on dictionary insertion order, which is harder to reason about. |
| `[0]` | Take the first pair after sorting. | `max` could also find the largest, but it would need a custom tie rule; sorting makes the rule explicit. |

### `format_report` (lines 105–117)

```python
total_minutes = total_seconds // SECONDS_PER_MINUTE
if winner is None:
    top_line = "Top artist: none, 0 min"
else:
    artist, seconds = winner
    top_line = f"Top artist: {artist}, {seconds // SECONDS_PER_MINUTE} min"
return f"Minutes listened: {total_minutes}\n{top_line}"
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `// SECONDS_PER_MINUTE` | Integer division rounds down: 359 // 60 = 5. | Using `/` would produce a float like 5.983 and the output would not match. `round()` would round 150 seconds to 3 minutes, which is wrong for this task. |
| `if winner is None` | Handles the empty-file case explicitly. | Without it, unpacking `None` would crash. |
| `seconds // 60` | The artist's own total is also floored from seconds, not from the grand total. | Rounding the artist after rounding the total is not the same thing. |
| f-string with `\n` | Builds exactly two lines. | `print` adds one final newline, giving the required output. |
| `"none, 0 min"` | A documented choice for an empty week. | The task does not specify empty input. Crashing would be worse; inventing an artist would be dishonest. |

### `main` (lines 120–152)

```python
parser = argparse.ArgumentParser(description=...)
parser.add_argument("plays_file", nargs="?", type=Path, help=...)
args = parser.parse_args(argv)

path = args.plays_file
if path is None:
    path = Path(__file__).resolve().with_name("plays.txt")
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `ArgumentParser` | Creates the `python task1.py --help` interface. | A hand-written parser is more code and easier to get wrong. |
| `nargs="?"` | The file argument is optional. | `python task1.py` works with the provided file. |
| `type=Path` | Converts the string to a `Path` object. | The rest of the code can use `.open()` and path operations. |
| `Path(__file__).resolve().with_name("plays.txt")` | Finds `plays.txt` next to the script, not in the current directory. | `python task1.py` then works from `task1/` or from the repository root. If I used plain `"plays.txt"`, running from the root would fail. |

```python
try:
    plays = read_plays(path)
except (OSError, ValueError) as exc:
    print(f"error: {exc}", file=sys.stderr)
    return 1

totals = artist_seconds(plays)
total_seconds = sum(totals.values())
winner = top_artist(totals)
print(format_report(total_seconds, winner))
return 0
```

| Line group | Plain English | Why / what breaks if removed |
| --- | --- | --- |
| `except (OSError, ValueError)` | Catches missing files, permission errors, bad lines, and bad numbers. | Without it, a user sees a traceback instead of a one-line explanation. |
| `file=sys.stderr` | Errors go to the error stream, not into normal output. | Shell pipelines can separate successful output from errors. |
| `return 1` | Non-zero exit status means failure. | Scripts and CI can detect the failure. |
| `sum(totals.values())` | Total seconds is the sum of all artist totals. | This is the same as summing every play once. It avoids a second pass over the plays. |
| `return 0` | Success exit status. | Standard command-line behavior. |
| `raise SystemExit(main())` | Passes the return value to the operating system. | `if __name__ == "__main__"` prevents the program from running when the module is imported by tests. |

---

## 5. `test_task1.py`, grouped by test class

The tests insert the script's directory into `sys.path` so they work whether
they are launched from `task1/` or from the repository root.

### Test data

```python
HAND_MADE_PLAYS = """\
2026-03-09 16:30 | Artist B | Song 1 | 150
2026-03-09 16:33 | Artist A | Song 2 | 100
2026-03-09 16:36 | Artist A | Song 3 | 80
2026-03-09 16:39 | Artist B | Song 4 | 29
"""
```

Hand calculation:

- Artist A = 100 + 80 = 180 seconds = 3 minutes.
- Artist B = 150 + 29 = 179 seconds = 2 minutes.
- Total = 359 seconds = 5 minutes (not 6).
- Top artist = A, because 180 > 179.

The file deliberately has a total that is not a multiple of 60 and an artist
total that is not a multiple of 60. That makes rounding errors visible.

### `ParsePlayLineTests`

| Test | What it checks | Why it matters |
| --- | --- | --- |
| `test_parses_a_valid_line` | A normal line becomes `("Kite Theory", "Stringless", 195)`. | This is the happy path. |
| `test_accepts_unicode_names` | `Zoë Mirel` / `Été Sans Fin` survive. | The real data contains Unicode; an encoding bug would corrupt names. |
| `test_rejects_wrong_number_of_fields` | A missing field raises an error mentioning "expected 4 fields". | Prevents silent skips. |
| `test_rejects_invalid_timestamp` | Month 13 is rejected. | `strptime` is stricter than a regex and catches impossible dates. |
| `test_rejects_empty_artist` / `test_rejects_empty_track` | Whitespace-only fields are rejected. | They would otherwise become real names. |
| `test_rejects_non_integer_seconds` | `"19.5"` is rejected. | The input format says whole seconds. |
| `test_rejects_negative_seconds` | `-1` is rejected. | A negative play would corrupt totals. |

### `ReadPlaysTests`

| Test | What it checks | Why it matters |
| --- | --- | --- |
| `test_reads_hand_made_file` | Four lines become four tuples. | Tests the file loop, not just the parser. |
| `test_empty_file_has_no_plays` | An empty file returns `[]`. | Empty input is a valid edge case, not a crash. |
| `test_blank_line_is_rejected` | A second newline creates a blank line and raises. | Documents the strict decision instead of leaving it implicit. |

The helper `_write` uses `tempfile.NamedTemporaryFile(delete=False)` and
`self.addCleanup(...unlink, missing_ok=True)`, so every temporary file is
removed even if an assertion fails.

### `AggregationTests`

| Test | What it checks | Why it matters |
| --- | --- | --- |
| `test_hand_computed_report` | Totals, winner, and exact two-line report. | Ties the whole pipeline to hand arithmetic. |
| `test_rounds_down` | 359 seconds → 5 minutes; 179 → 2. | Directly tests the prompt's rounding rule. |
| `test_tie_is_broken_by_artist_name` | `Zed` and `Ada` both have 150; `Ada` wins. | `TASK.md` does not define ties, so the chosen rule is tested. |
| `test_empty_totals` | `top_artist({})` is `None`; report says "none". | Covers the empty-week branch. |

### `RealDataTests`

| Test | What it checks | Why it matters |
| --- | --- | --- |
| `test_real_file_totals_and_top_artist` | 217 plays, 38,753 seconds, Velvet Arcade 7,505. | Independent constants catch accidental changes to parsing or grouping. |
| `test_real_file_exact_output` | Captures stdout and compares the exact two lines. | Tests the CLI behavior and output formatting, including the final newline. |
| `test_missing_file_reports_an_error` | Exit code 1 and an `error:` message. | Tests error handling, not only the happy path. |

---

## 6. Trace on the tiny file

Start with `totals = {}`.

The four input lines are:

```
2026-03-09 16:30 | Artist B | Song 1 | 150
2026-03-09 16:33 | Artist A | Song 2 | 100
2026-03-09 16:36 | Artist A | Song 3 | 80
2026-03-09 16:39 | Artist B | Song 4 | 29
```

| Step | Artist | Seconds | `totals` after the step |
| --- | --- | --- | --- |
| 1 | Artist B | 150 | `{"Artist B": 150}` |
| 2 | Artist A | 100 | `{"Artist B": 150, "Artist A": 100}` |
| 3 | Artist A | 80 | `{"Artist B": 150, "Artist A": 180}` |
| 4 | Artist B | 29 | `{"Artist B": 179, "Artist A": 180}` |

`total_seconds = 179 + 180 = 359`.
`total_minutes = 359 // 60 = 5`.

Sort key values:

- Artist B: `(-179, "Artist B")`
- Artist A: `(-180, "Artist A")`

`-180 < -179`, so Artist A comes first. Winner = `("Artist A", 180)`.
Artist A minutes = `180 // 60 = 3`.

Final text:

```
Minutes listened: 5
Top artist: Artist A, 3 min
```

---

## 7. Glossary

| Term | Meaning in this task |
| --- | --- |
| **UTF-8** | An encoding that represents Unicode characters such as `ë` and `É` as bytes. Reading with the wrong encoding corrupts names. |
| **Context manager** | The `with open(...) as file:` pattern. It closes the file automatically, even on an error. |
| **Tuple** | An immutable ordered group, here `(artist, track, seconds)`. |
| **Tuple unpacking** | Assigning the parts at once: `a, b, c = pair`. |
| **Dictionary** | A mapping from keys to values; here artist name → seconds. Average lookup is O(1). |
| **`.get(key, default)`** | Returns the value if the key exists, otherwise the default. Avoids `KeyError` for a new artist. |
| **Sorting with a key function** | `sorted(items, key=...)` compares the value returned by `key` instead of the whole item. |
| **Lambda** | A small anonymous function. `lambda item: (-item[1], item[0])` is the sort key here. |
| **Stable sort** | Python's sort keeps the original order of equal elements. I do not rely on this because the name is an explicit second key. |
| **Tie-break** | A rule for equal values. I use artist name ascending. |
| **Floor division (`//`)** | Division that discards the fractional part: `359 // 60 == 5`. |
| **f-string** | A string literal with `{expression}` placeholders, such as `f"{minutes} min"`. |
| **Exception** | An error object. `ValueError` means a value is wrong; `OSError` covers file problems. |
| **`raise ... from exc`** | Raises a new exception while preserving the original one as its cause. |
| **argparse** | The standard-library command-line parser. It creates `--help` and validates arguments. |
| **`Path`** | A path object with methods such as `.open()` and `.with_name()`. |
| **`__file__`** | The path of the current Python file. |
| **`if __name__ == "__main__"`** | Runs the CLI only when the file is executed, not when it is imported by tests. |
| **Exit code** | `0` means success; non-zero means failure. |
| **Type annotation** | The `: str`, `: int`, `-> ...` labels. They document intent; Python does not enforce them at runtime. |
| **Unicode code point order** | Python compares strings by code point. For ordinary Latin letters this looks alphabetical; `"Ada" < "Zed"` is true. |

---

## 8. Design decisions and trade-offs

1. **Strict parsing instead of silent skipping.**
   A malformed row raises an error with a line number. The alternative — skip
   bad rows — would produce a plausible-looking but wrong total. For an
   admission task, being explicit is better.

2. **Seconds are summed, minutes are displayed.**
   This follows the task literally. It also avoids a class of bugs where
   rounding each play or each artist changes the answer.

3. **Ranking by seconds, not by the displayed minute count.**
   Two artists can both display 1 minute but have different real listening
   time. The artist with more seconds is "listened to most".

4. **Deterministic tie-break by name.**
   The task does not specify ties. A deterministic rule makes tests and reruns
   reliable. The alternative, relying on dictionary insertion order, is fragile
   and depends on file order.

5. **Script-relative default path.**
   It makes `python task1.py` work from both `task1/` and the repository root.
   The trade-off is that the default is not "the `plays.txt` in my current
   directory". A user can still pass an explicit path.

6. **No pandas.**
   This is a 217-line file and the task asks for Python. The standard library is
   enough, and the solution is easy to run anywhere.

7. **Validate fields that are not used.**
   The timestamp and track are not needed for the totals, but validating them
   catches corrupted input. The trade-off is strictness: a file with a slightly
   different date format is rejected. That is documented.

8. **Duplication between task 1 and task 2.**
   The parser is repeated so each folder is self-contained. A shared module
   would reduce duplication but would couple the submissions and make one
   folder depend on another.

---

## 9. Five interview questions and strong answers

### Q1. Why sum seconds before converting to minutes?

Because rounding is not linear. Suppose three plays are 59, 59 and 59 seconds.
If I rounded each to minutes first, I would get 0 + 0 + 0 = 0. If I sum first,
177 seconds is 2 minutes. The task says to add seconds first, and that is also
the only way to avoid losing time repeatedly.

### Q2. Why rank by seconds rather than by the rounded minutes you print?

The printed minutes are a lossy view. 119 seconds and 61 seconds both print as
1 minute, but 119 seconds is more listening. If I sorted by rounded minutes and
then by name, an artist with 61 seconds could beat an artist with 119 seconds
just because the name is alphabetically earlier. Ranking by the underlying
seconds is faithful to "listened to most".

### Q3. The timestamp is not used in the calculation. Why validate it at all?

It is a cheap integrity check. If a row has a missing or impossible timestamp,
that is evidence the file is malformed, and other fields may be wrong too.
Failing loudly with the line number is safer than silently adding the row. The
trade-off is that I reject formats outside `YYYY-MM-DD HH:MM`; I documented
that choice rather than guessing.

### Q4. Why not use `max(totals, key=totals.get)`?

It is shorter, but it does not define what happens on a tie. `max` returns the
first maximum in iteration order, which depends on the order artists first
appeared in the file. I want the output to be reproducible and the tie rule to
be visible, so I sort by `(-seconds, name)` and take the first item.

### Q5. How would this change for a file with 100 million plays?

I would not keep every parsed play in a list. I would stream the file line by
line, update the dictionary immediately, and keep only the dictionary. Memory
would be O(number of artists), not O(number of plays). If even the number of
artists were huge, I could keep a fixed-size heap of the top candidates, but
with a realistic number of artists the dictionary is fine. I would also process
the file in binary or with a faster parser if profiling showed the text parsing
was the bottleneck.

---

## 10. Questions to test yourself

1. What is the exact output if the file contains only one play of 59 seconds?
2. What happens if two artists have 120 and 61 seconds? Which is first, and why?
3. Why does the program return exit code 1 for a missing file?
4. What would change if the separator were `"|"` without spaces?
5. Where exactly is the total converted from seconds to minutes?

If you can answer these and explain the code without looking, you can explain
task 1.
