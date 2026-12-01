# Task 1 — My week in music

## The problem in my words

`plays.txt` contains one week of listening. Every line is one play:

```
2026-03-09 16:30 | Kite Theory | Stringless | 195
```

The last field is the number of seconds the track was played. I have to add up
all those seconds, print the total as whole minutes rounded down, and print the
artist with the most seconds together with that artist's whole minutes.

## How to run

From this folder:

```bash
cd task1
python task1.py
```

To use another file:

```bash
python task1.py path/to/plays.txt
```

The default is `plays.txt` next to `task1.py`, not the current directory, so the
command also works if it is started from the repository root.

## How to run the tests

```bash
cd task1
python -m unittest -v test_task1.py
```

The first tests use a four-line file with answers I can check by hand. The last
tests use the real `plays.txt` and check the exact two lines required by
`TASK.md`.

## Approach and why

1. Read the file line by line and validate each row. I split on the exact
   separator `" | "` because that is the format in `TASK.md`. A row with a
   different number of fields is an error, not something to skip.
2. Keep a dictionary from artist name to total seconds. Adding seconds first is
   important: the task says to sum seconds and only then round down. Rounding
   every play or every artist before adding would give a different answer.
3. Sort the dictionary by seconds descending and artist name ascending for a
   deterministic tie-break. Take the first item.
4. Convert the total seconds and the winner's seconds to minutes with integer
   division (`// 60`), which rounds down.

I considered sorting all plays by artist and using `itertools.groupby`, but a
dictionary is simpler, uses one pass, and does not require the input to be
sorted.

## What the output means

For the provided file the program prints exactly:

```
Minutes listened: 645
Top artist: Velvet Arcade, 125 min
```

`645` is `38,753 // 60`, and `125` is `7,505 // 60`.

## Assumptions and decisions

- **Tie rule:** if two artists have the same number of seconds, the artist name
  that comes first in ascending Unicode order wins. `TASK.md` does not define a
  tie rule, so I chose one that is deterministic and documented.
- **Ranking uses seconds, not displayed minutes.** An artist with 119 seconds
  beats one with 61 seconds, even though both display as 1 minute. Ranking by
  the displayed, rounded value could let alphabetical order decide between
  artists whose real listening time differs.
- **Empty input:** I print `Minutes listened: 0` and
  `Top artist: none, 0 min`. The task does not cover this case, but crashing on
  a valid empty file would be unhelpful.
- **Blank lines are errors.** Every line in this format is a play, so a blank
  line probably means the file was edited by accident. Silently ignoring it
  could hide a problem.
- **The timestamp is validated but not used.** Task 1 only needs seconds and
  artists, but checking the timestamp catches malformed rows early.
- I do not modify `plays.txt`.

## Edge cases covered by tests

- The prompt's rounding example: 150 seconds is 2 minutes.
- A total that is not a multiple of 60 seconds (359 seconds → 5 minutes).
- A tie between two artists (resolved by name).
- An empty file.
- A blank line.
- A missing file and a clear error message.
- Malformed rows: wrong field count, impossible date, empty artist or track,
  non-integer seconds, negative seconds.
- Unicode names such as `Zoë Mirel` and `Été Sans Fin`.
- The real data: 217 plays, 38,753 seconds, exactly the required output.

## Complexity

If there are `n` plays and `a` distinct artists, reading and summing takes
`O(n)` time and `O(a)` extra space. Sorting the artists takes `O(a log a)`
time. For one week this is tiny.

## Limitations and possible improvements

- The parser assumes song titles and artist names never contain the exact
  separator `" | "`. That is the format defined by the task; a CSV or JSON
  format would be safer for arbitrary text.
- I validate the timestamp shape but do not check that plays are in
  chronological order or that a track is not longer than a day. Neither matters
  for the requested totals.
- If the file were huge, I could stream it instead of keeping every parsed play
  in a list. For one week, keeping the list makes the code easier to test and
  read.
- A future version could accept seconds with a decimal point and document how
  to round them, but `TASK.md` says seconds are whole numbers.
