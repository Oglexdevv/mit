# Task 1 — Your week in music

`plays.txt` is one week of listening. Each line is one play: when it ended, the artist, the track, and for how many seconds it was played, separated by ` | `:

```
2026-03-09 16:30 | Kite Theory | Stringless | 195
2026-03-09 16:33 | The Copper Foxes | Bricks | 175
```

Write `task1.py` that reads `plays.txt` and prints how many minutes were listened in total and the artist listened to most, with their minutes. For this `plays.txt` it prints:

```
Minutes listened: 645
Top artist: Velvet Arcade, 125 min
```

Add up the seconds first, then turn them into whole minutes, rounding down: 150 seconds is 2 minutes.

In your `README.md`, say how to run your program.

## Reading (not mandatory)

- [The Python Tutorial](https://docs.python.org/3/tutorial/), especially [reading files](https://docs.python.org/3/tutorial/inputoutput.html#reading-and-writing-files) and [dictionaries](https://docs.python.org/3/tutorial/datastructures.html#dictionaries)
- [`max`](https://docs.python.org/3/library/functions.html#max)
