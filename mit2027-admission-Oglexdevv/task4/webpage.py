"""HTML pages for the task 4 service.

The pages are deliberately self-contained: all CSS and the small upload script
are inline, so the service needs no internet connection and no static-file
directory. Every value that comes from an uploaded history is HTML-escaped
before it is placed in the page.
"""

from __future__ import annotations

import html

MONTH_KEYS = tuple(f"{month:02d}" for month in range(1, 13))
MONTH_LABELS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

PAGE_STYLE = """
:root {
  color-scheme: dark;
  --panel: rgba(23, 18, 43, 0.78);
  --panel-border: rgba(255, 255, 255, 0.11);
  --text: #f7f4ff;
  --muted: #b9b2d0;
  --accent: #b69cff;
  --accent-2: #6ee7d8;
  --danger: #ff9aa7;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  min-height: 100vh;
  color: var(--text);
  font-family: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
  background:
    radial-gradient(circle at 12% -5%, rgba(113, 76, 255, 0.40), transparent 34rem),
    radial-gradient(circle at 94% 10%, rgba(33, 211, 183, 0.18), transparent 30rem),
    linear-gradient(160deg, #080611 0%, #0e0a1d 52%, #080611 100%);
  background-attachment: fixed;
}
.wrap {
  width: min(940px, 100%);
  margin: 0 auto;
  padding: 46px 22px 76px;
}
.eyebrow {
  margin: 0 0 14px;
  color: var(--accent);
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.20em;
  text-transform: uppercase;
}
.hero { padding: 12px 0 34px; }
.hero h1 {
  margin: 0;
  font-size: clamp(3.1rem, 10vw, 6.4rem);
  line-height: 0.92;
  letter-spacing: -0.055em;
}
.hero-year {
  display: block;
  margin-bottom: 12px;
  font-size: clamp(4.8rem, 19vw, 10.5rem);
  font-weight: 800;
  line-height: 0.80;
  letter-spacing: -0.075em;
  background: linear-gradient(115deg, #ffffff 8%, #c8b7ff 48%, #6ee7d8 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.lede {
  max-width: 34rem;
  margin: 22px 0 0;
  color: var(--muted);
  font-size: clamp(1.02rem, 2.4vw, 1.22rem);
  line-height: 1.55;
}
.panel {
  margin: 20px 0;
  padding: clamp(20px, 4vw, 34px);
  border: 1px solid var(--panel-border);
  border-radius: 24px;
  background: var(--panel);
  box-shadow: 0 24px 70px rgba(0, 0, 0, 0.24);
  backdrop-filter: blur(12px);
}
.panel h2 {
  margin: 0 0 22px;
  font-size: 0.82rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--accent);
}
.total-card {
  display: flex;
  align-items: baseline;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 34px;
  padding: 24px 28px;
  border: 1px solid var(--panel-border);
  border-radius: 22px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0.025));
}
.total-number {
  font-size: clamp(3rem, 9vw, 5.4rem);
  font-weight: 800;
  line-height: 0.9;
  letter-spacing: -0.05em;
}
.total-label {
  color: var(--muted);
  font-size: 1rem;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.artist-list, .track-list { margin: 0; padding: 0; list-style: none; }
.artist-list li { padding: 14px 0 16px; border-top: 1px solid rgba(255, 255, 255, 0.07); }
.artist-list li:first-child { padding-top: 0; border-top: 0; }
.artist-row {
  display: grid;
  grid-template-columns: 2.1rem minmax(0, 1fr) auto;
  gap: 12px;
  align-items: baseline;
}
.rank {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  font-size: 0.82rem;
}
.name { overflow-wrap: anywhere; font-weight: 650; }
.value {
  color: var(--accent-2);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.bar-track {
  height: 7px;
  margin: 9px 0 0 calc(2.1rem + 12px);
  overflow: hidden;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.07);
}
.bar-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #8d6bff, #6ee7d8);
}
.track-list li {
  display: grid;
  grid-template-columns: 2.1rem minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
  padding: 13px 0;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}
.track-list li:first-child { padding-top: 0; border-top: 0; }
.track-title { display: block; overflow-wrap: anywhere; font-weight: 650; }
.track-artist { display: block; margin-top: 3px; color: var(--muted); font-size: 0.9rem; }
.plays { color: var(--accent-2); font-variant-numeric: tabular-nums; white-space: nowrap; }
.chart {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 8px;
  align-items: end;
  min-height: 210px;
}
.month { display: flex; min-width: 0; flex-direction: column; align-items: center; gap: 7px; }
.month-bar-area {
  display: flex;
  width: 100%;
  height: 150px;
  align-items: flex-end;
}
.month-bar {
  width: 100%;
  min-height: 0;
  border-radius: 5px 5px 2px 2px;
  background: linear-gradient(180deg, #b69cff, #6d4bd8);
  box-shadow: 0 0 18px rgba(182, 156, 255, 0.18);
}
.month-value {
  color: var(--muted);
  font-size: 0.62rem;
  font-variant-numeric: tabular-nums;
}
.month-label { color: var(--text); font-size: 0.68rem; }
.empty { margin: 0; color: var(--muted); line-height: 1.55; }
.footer {
  padding: 16px 4px 0;
  color: var(--muted);
  font-size: 0.82rem;
  line-height: 1.6;
}
.footer a { color: var(--accent-2); }
a { color: var(--accent-2); }
.upload-form { display: grid; gap: 18px; }
.field { display: grid; gap: 8px; color: var(--muted); font-size: 0.86rem; }
.field input {
  width: 100%;
  padding: 12px 13px;
  border: 1px solid var(--panel-border);
  border-radius: 12px;
  color: var(--text);
  background: rgba(5, 3, 12, 0.55);
  font: inherit;
}
.field input[type="file"] { padding: 10px; }
.field input:focus-visible, button:focus-visible {
  outline: 2px solid var(--accent-2);
  outline-offset: 2px;
}
.form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
button {
  justify-self: start;
  padding: 13px 22px;
  border: 0;
  border-radius: 999px;
  color: #100b20;
  background: linear-gradient(100deg, #c8b7ff, #6ee7d8);
  font: inherit;
  font-weight: 750;
  cursor: pointer;
}
button:hover { filter: brightness(1.07); }
button:disabled { cursor: wait; opacity: 0.65; }
.status { min-height: 1.4em; margin: 0; color: var(--muted); }
.status.error { color: var(--danger); }
.hint { margin: 0; color: var(--muted); font-size: 0.86rem; line-height: 1.6; }
pre {
  margin: 0;
  padding: 16px;
  overflow-x: auto;
  border: 1px solid var(--panel-border);
  border-radius: 14px;
  background: rgba(5, 3, 12, 0.55);
  color: #dcd6f0;
  font-size: 0.82rem;
  line-height: 1.55;
}
code { font-family: "Cascadia Code", "Consolas", monospace; }
.steps { margin: 0; padding-left: 1.15rem; color: var(--muted); line-height: 1.7; }
.steps strong { color: var(--text); }
@media (max-width: 620px) {
  .form-row { grid-template-columns: 1fr; }
  .chart { gap: 4px; }
  .month-value { display: none; }
  .month-label { font-size: 0.58rem; }
  .total-card { padding: 20px; }
}
"""

HOME_SCRIPT = """
<script>
const form = document.getElementById("upload-form");
const statusLine = document.getElementById("status");
const submitButton = document.getElementById("submit-button");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  statusLine.className = "status";
  statusLine.textContent = "Uploading your history…";

  const file = document.getElementById("history-file").files[0];
  if (!file) {
    statusLine.className = "status error";
    statusLine.textContent = "Choose a JSON history file first.";
    return;
  }

  const year = document.getElementById("year").value;
  const top = document.getElementById("top").value;
  submitButton.disabled = true;

  try {
    const text = await file.text();
    const response = await fetch("/histories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: text
    });
    const data = await response.json();
    if (!response.ok) {
      const message = data.error ? data.error.message : "Upload failed.";
      throw new Error(message);
    }
    const target = data.html_url
      + "?year=" + encodeURIComponent(year)
      + "&top=" + encodeURIComponent(top);
    window.location.assign(target);
  } catch (error) {
    statusLine.className = "status error";
    statusLine.textContent = error.message;
    submitButton.disabled = false;
  }
});
</script>
"""


def escape(value: object) -> str:
    """Escape a value for safe interpolation into HTML text or attributes."""
    return html.escape(str(value), quote=True)


def number(value: int) -> str:
    """Format an integer with thousands separators for the page."""
    return f"{value:,}"


def page(title: str, body: str, script: str = "") -> str:
    """Wrap ``body`` in a complete, self-contained HTML document."""
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(title)}</title>\n"
        f"<style>{PAGE_STYLE}</style>\n"
        "</head>\n"
        "<body>\n"
        f"{body}\n"
        f"{script}\n"
        "</body>\n"
        "</html>\n"
    )


def render_home_page(default_year: int) -> str:
    """Render the upload page shown at ``/``."""
    body = f"""
<main class="wrap">
  <header class="hero">
    <p class="eyebrow">Arvenia Music</p>
    <h1>Your year<br>in music.</h1>
    <p class="lede">Upload the listening history from your Arvenia account and
    turn it into a page worth sharing. No account, no ads, no playlists to
    curate.</p>
  </header>

  <section class="panel">
    <h2>Upload a history</h2>
    <form id="upload-form" class="upload-form">
      <label class="field" for="history-file">
        History JSON
        <input id="history-file" name="history" type="file"
               accept=".json,application/json" required>
      </label>
      <div class="form-row">
        <label class="field" for="year">
          Year
          <input id="year" name="year" type="number" min="1" max="9999"
                 value="{int(default_year)}" required>
        </label>
        <label class="field" for="top">
          Artists and tracks to show
          <input id="top" name="top" type="number" min="0" max="100"
                 value="5" required>
        </label>
      </div>
      <button id="submit-button" type="submit">Create my year</button>
      <p id="status" class="status" role="status" aria-live="polite"></p>
    </form>
    <p class="hint">The upload is stored on this server under a random id. Keep
    the page link: it is the only key needed to open the summary again.</p>
  </section>

  <section class="panel">
    <h2>How it works</h2>
    <ol class="steps">
      <li><strong>Upload</strong> the <code>history.json</code> file from the
      music service.</li>
      <li><strong>Choose</strong> a year and how many artists and tracks to
      show.</li>
      <li><strong>Share</strong> the resulting page, or fetch the same summary
      as JSON.</li>
    </ol>
  </section>

  <section class="panel">
    <h2>From the command line</h2>
    <pre><code>curl -X POST http://localhost:8000/histories \\
  -H "Content-Type: application/json" \\
  --data-binary @history.json

curl "http://localhost:8000/histories/ID/year.json?year=2026&amp;top=5"</code></pre>
  </section>

  <footer class="footer">
    Plays shorter than 30 seconds and podcast episodes are not counted, just
    like in the yearly recap.
  </footer>
</main>
"""
    return page("Your year in music", body, HOME_SCRIPT)


def render_year_page(summary: dict[str, object]) -> str:
    """Render the shareable HTML summary for one year.

    ``summary`` is exactly the dictionary returned by
    :func:`yearinmusic.build_year_summary`.
    """
    year = int(summary["year"])
    minutes = int(summary["minutes"])
    artists = summary["top_artists"]
    tracks = summary["top_tracks"]
    months = summary["minutes_by_month"]

    max_artist_minutes = max(
        (int(artist["minutes"]) for artist in artists), default=0
    )
    artist_items: list[str] = []
    for rank, artist in enumerate(artists, start=1):
        name = escape(artist["name"])
        artist_minutes = int(artist["minutes"])
        width = (
            artist_minutes / max_artist_minutes * 100
            if max_artist_minutes
            else 0.0
        )
        artist_items.append(
            '<li>'
            '<div class="artist-row">'
            f'<span class="rank">{rank:02d}</span>'
            f'<span class="name">{name}</span>'
            f'<span class="value">{number(artist_minutes)} min</span>'
            "</div>"
            '<div class="bar-track">'
            f'<span class="bar-fill" style="width: {width:.1f}%"></span>'
            "</div>"
            "</li>"
        )
    artists_html = (
        '<ol class="artist-list">' + "".join(artist_items) + "</ol>"
        if artist_items
        else '<p class="empty">No counted music plays for this year.</p>'
    )

    track_items: list[str] = []
    for rank, track in enumerate(tracks, start=1):
        track_items.append(
            "<li>"
            f'<span class="rank">{rank:02d}</span>'
            "<div>"
            f'<span class="track-title">{escape(track["name"])}</span>'
            f'<span class="track-artist">{escape(track["artist"])}</span>'
            "</div>"
            f'<span class="plays">{number(int(track["plays"]))} plays</span>'
            "</li>"
        )
    tracks_html = (
        '<ol class="track-list">' + "".join(track_items) + "</ol>"
        if track_items
        else '<p class="empty">No counted tracks for this year.</p>'
    )

    max_month = max((int(value) for value in months.values()), default=0)
    month_items: list[str] = []
    for key, label in zip(MONTH_KEYS, MONTH_LABELS):
        value = int(months.get(key, 0))
        height = value / max_month * 100 if max_month else 0.0
        month_items.append(
            '<div class="month">'
            '<div class="month-bar-area">'
            f'<span class="month-bar" style="height: {height:.1f}%"></span>'
            "</div>"
            f'<span class="month-value">{number(value)}</span>'
            f'<span class="month-label">{label}</span>'
            "</div>"
        )

    body = f"""
<main class="wrap">
  <header class="hero">
    <p class="eyebrow">Arvenia Music · Year in Music</p>
    <h1><span class="hero-year">{year}</span>Your year<br>in music.</h1>
    <p class="lede">Every play, every late-night repeat, counted. This is what
    your listening looked like.</p>
    <div class="total-card">
      <span class="total-number">{number(minutes)}</span>
      <span class="total-label">minutes listened</span>
    </div>
  </header>

  <section class="panel">
    <h2>Top artists</h2>
    {artists_html}
  </section>

  <section class="panel">
    <h2>Top tracks</h2>
    {tracks_html}
  </section>

  <section class="panel">
    <h2>Month by month</h2>
    <div class="chart">
      {''.join(month_items)}
    </div>
  </section>

  <footer class="footer">
    <p>Plays shorter than 30 seconds and podcast episodes are not counted.</p>
    <p>This page is generated from a history uploaded to this service. Anyone
    with the link can open it. <a href="/">Upload another history</a>.</p>
  </footer>
</main>
"""
    return page(f"{year} in music", body)
