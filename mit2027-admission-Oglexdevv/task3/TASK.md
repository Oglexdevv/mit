# Task 3 — Your year in music

`history.json` is a year of listening, downloaded from the music service of Arvenia: a JSON list of records, one record per play.

```json
{
  "ts": "2026-02-01T08:21:10Z",
  "platform": "android",
  "ms_played": 190850,
  "conn_country": "AV",
  "master_metadata_track_name": "Été Sans Fin",
  "master_metadata_album_artist_name": "Zoë Mirel",
  "master_metadata_album_album_name": "Douceur",
  "episode_name": null,
  "episode_show_name": null,
  "reason_start": "clickrow",
  "reason_end": "trackdone",
  "shuffle": false,
  "skipped": false,
  "offline": false,
  "incognito_mode": false
}
```

The fields that matter:

- `ts` — when the play ended, in the form `2026-02-01T08:21:10Z`; the date at its start is the date of the play;
- `ms_played` — how many milliseconds it was played;
- `master_metadata_track_name` and `master_metadata_album_artist_name` — the track and the artist. Podcast plays have neither; their `episode_name` names the episode.

Write `task3.py` that reads the file and writes the listener's year in music as JSON:

```
python task3.py history.json --year 2026 --top 5 --out year.json
```

- The first argument is the history file.
- `--year` is the year to sum up; it is required.
- `--top` is how many artists and tracks to list; 5 if not given.
- `--out` is the file to write; without it, print the JSON to the screen.

Two kinds of plays do not count: podcasts, and plays shorter than 30 seconds (`ms_played` below 30000).

For `history.json` and `--year 2026` the result is:

```json
{
  "year": 2026,
  "minutes": 41330,
  "top_artists": [
    {"name": "The Copper Foxes", "minutes": 4208},
    {"name": "Selene Oaks", "minutes": 2738},
    {"name": "DJ Parallax", "minutes": 2302},
    {"name": "Ember & Ash", "minutes": 2092},
    {"name": "Nova Rell", "minutes": 1920}
  ],
  "top_tracks": [
    {"name": "Cold Coffee", "artist": "The Copper Foxes", "plays": 296},
    {"name": "Moonwater", "artist": "Selene Oaks", "plays": 272},
    {"name": "Lowlight", "artist": "DJ Parallax", "plays": 204},
    {"name": "Phoenix Road", "artist": "Ember & Ash", "plays": 184},
    {"name": "Run the Hill", "artist": "The Copper Foxes", "plays": 160}
  ],
  "minutes_by_month": {"01": 3498, "02": 2785, "03": 3693, "04": 3232, "05": 3730, "06": 3872, "07": 3298, "08": 3524, "09": 3409, "10": 2879, "11": 3682, "12": 3720}
}
```

- `minutes` — the total `ms_played` of the plays that count, in whole minutes rounded down. Each artist's minutes and each month's minutes are computed the same way from their own milliseconds.
- `top_artists` — artists by minutes, most first.
- `top_tracks` — tracks by the number of plays that count, most first. A track is a track name together with its artist.
- `minutes_by_month` — all twelve months, `"01"` to `"12"`, 0 for a month without plays.

Spaces and line breaks in your JSON do not matter; the keys and the values do.

In your `README.md`, say how to run your program, with an example.

Tests are recommended but not required. If you write them, with `unittest` or `pytest`, say in your `README.md` how to run them too.

## Reading (not mandatory)

- [`json`](https://docs.python.org/3/library/json.html)
- [`argparse` tutorial](https://docs.python.org/3/howto/argparse.html)
- [`unittest`](https://docs.python.org/3/library/unittest.html) or [pytest: get started](https://docs.pytest.org/en/stable/getting-started.html)
