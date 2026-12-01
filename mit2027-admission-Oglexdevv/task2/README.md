# Task 2 — My top 5

## The problem in my words

The input is the same `plays.txt` as in task 1: one play per line, with the
artist and the number of seconds played. I have to print the five artists with
the most listening time, most-listened first, with each artist's whole minutes
rounded down.

For the provided file the required output is:

```
Top 5 artists:
1. Velvet Arcade: 125 min
2. Cleo Wren: 56 min
3. Lumi Starling: 42 min
4. The Copper Foxes: 35 min
5. Aurelio Banks: 30 min
```

## How to run

From this folder:

```bash
cd task2
python task2.py
```

Or with another file:

```bash
python task2.py path/to/plays.txt
```

The default is `plays.txt` next to `task2.py`, so it also works when started
from the repository root.

## How to run the tests

```bash
cd task2
python -m unittest -v test_task2.py
```

The handmade file has six artists, so the tests check that the sixth is left
out, that the numbering is right, and that a tie is broken deterministically.
The real-data test checks the exact five lines from `TASK.md`.

## Approach and why

1. Parse and validate every line exactly as in task 1. I kept task 2
   self-contained instead of importing task 1, so the folder can be run on its
   own.
2. Build a dictionary from artist to total **seconds**. This is the important
   part: the task says to add up seconds first and only then round to minutes.
3. Sort by seconds descending, then by artist name ascending to break ties.
4. Take the first five and print each artist's seconds divided by 60 with
   integer division (`//`), which rounds down.

I considered using a heap (`heapq.nlargest`) to avoid sorting all artists. With
38 artists in the real data, sorting is simpler and the difference is
negligible. A heap would be a reasonable change if there were millions of
artists.

## Assumptions and decisions

- **Ranking uses seconds, not displayed minutes.** For example, 119 seconds and
  61 seconds both display as 1 minute, but 119 seconds is more listening time,
  so that artist comes first. Sorting by rounded minutes and then by name could
  put the artist with 61 seconds first just because the name is alphabetically
  earlier.
- **Tie rule:** equal seconds are ordered by artist name in ascending Unicode
  order. `TASK.md` does not define ties, so I made the rule explicit and tested
  it.
- **Fewer than five artists:** I print the artists that exist and stop. I keep
  the header `Top 5 artists:` because that is the name of the requested report.
- **Empty input:** the header is printed with no rows below it.
- **Blank lines are errors**, as in task 1, so an accidental edit cannot change
  the ranking silently.
- The timestamp and track name are validated but do not affect the ranking.
- I do not modify `plays.txt`.

## Edge cases covered by tests

- A handmade six-artist file with known totals; the sixth artist is excluded.
- Rounding down: 179 seconds → 2 minutes.
- A tie in seconds, resolved by name.
- Two artists with the same displayed minutes but different seconds; ranking
  uses the real seconds.
- Fewer than five artists.
- An empty history.
- Limit 0 and a negative limit.
- Malformed fields, impossible timestamps, negative or non-integer seconds.
- Unicode artist and track names.
- The real data: exact required output and a check that the ranking is
  non-increasing by seconds.

## Complexity

With `n` plays and `a` artists, summing is `O(n)` time and `O(a)` space.
Sorting is `O(a log a)`. Taking five items is `O(1)`. The real file has 217
plays and a few dozen artists.

## Limitations and possible improvements

- The separator assumption is the same as in task 1: names may not contain
  `" | "`.
- If the input could be enormous, I would stream it and use a fixed-size heap
  for the top five instead of storing every play and sorting every artist.
- The report header always says "Top 5" even when fewer artists exist. That is
  intentional, but a more polished report could say "Top 2" in that case.
- The program prints only the top five. A future option could accept a
  different limit from the command line, but `TASK.md` fixes the number at five.
