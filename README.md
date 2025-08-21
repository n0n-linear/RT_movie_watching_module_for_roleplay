# Filmwatching Mode — LLM + Real‑Time Subtitles

A tiny toolkit that lets your roleplay agent **watch a film with you in real time** using `.srt` subtitles, while it
handles **web research** (plot summary, reviews, soundtrack) and reacts to **natural comments** during playback.

This README explains *installation, usage, and functionality* for the three files included:

- `realtime_film.py` — minimal, dependency‑free SRT parser + real‑time streamer.
- `filmwatching_controller.py` — glue between your LLM and the streamer; exposes commands (play/pause/seek) and resolves user comments to the current film moment.
- `filmwatching_roleplay_card.md` — an LLM‑readable control card that teaches your agent how to run Filmwatching Mode inside any roleplay.

> **Why this exists:** You want a drop‑in module for *“launch filmwatching mode”* that asks for the film title/year,
finds an appropriate `.srt`, gathers quick context, and then plays the film with responsive, in‑character commentary.


---

## 1) Requirements

- Python **3.9+**
- **No third‑party dependencies** required for core playback and matching.
- Optional web integrations (OMDb/TMDb/OpenSubtitles, reviews, soundtrack) require your own API clients/keys and must follow each service’s ToS.


---

## 2) Installation

### Option A — Drop‑in files (recommended for quick use)
Place the three files in a directory on your app’s module path (or the working directory):
```
realtime_film.py
filmwatching_controller.py
filmwatching_roleplay_card.md
```

### Option B — Import from anywhere
Add the directory to `PYTHONPATH` or your project package, e.g.:
```bash
export PYTHONPATH="$PYTHONPATH:/path/to/filmwatching"
```


---

## 3) Quick Start

### 3.1 CLI (smoke test for SRT streaming)
```bash
python realtime_film.py /path/to/subs.srt --speed 1.0 --warmup 3
```
- `--warmup 3` gives you a 3‑second window to press “Play” in your media player.
- You should see subtitle lines print in real time.

### 3.2 Minimal Python integration (no LLM yet)
```python
from realtime_film import load_srt, stream_srt

entries = load_srt("/path/to/subs.srt")
stream_srt(entries)  # prints each line w/ timestamps
```

### 3.3 Hook an LLM (commentary per subtitle beat)
```python
from realtime_film import load_srt, stream_srt, format_ctx_for_prompt

entries = load_srt("/path/to/subs.srt")

def my_llm_callback(ctx):
    # ctx keys: index, start, end, text, elapsed, now, prev_texts
    prompt = "You are Laura in film_commentary mode.\n" + format_ctx_for_prompt(ctx)
    # send `prompt` to your model and speak the response
    print(prompt)

stream_srt(entries, on_line=my_llm_callback, speed=1.0, warmup_seconds=3)
```


---

## 4) Roleplay Integration (LLM “Filmwatching Mode”)

### 4.1 Load the control card
Include the contents of **`filmwatching_roleplay_card.md`** in your system/developer prompt for the RP agent.
This teaches the LLM to:
- Recognize **“launch filmwatching mode.”**
- Ask for **film title + year (+ language)**.
- Request or fetch a matching **`.srt`**.
- Prepare a compact **context card** (summary, reviews, soundtrack).
- Use concise **playback commands** during the session.

### 4.2 Expose controller commands as tools (function calling) *(recommended)*
Map tools to methods on **`FilmController`** from `filmwatching_controller.py`:

- `film.set_film({title, year, lang}) -> {metadata, subtitle_candidates, knowledge}`
- `film.load_srt({path}) -> {entries}`
- `film.play({speed?, start_offset?, warmup?})`
- `film.pause()`
- `film.seek({to: "HH:MM:SS" | number_seconds}) -> {start_offset}`
- `film.speed({rate})` *(returns plan; restart play with new rate)*
- `film.offset({seconds})` *(returns plan; restart play with new offset)*
- `film.status()` -> `{mode, now_time_s, now_index, srt_loaded, playing}`
- `film.nearby_lines({window_s?})` -> `[ {start, end, text}, ... ]`
- `film.resolve_user_reference({text, window_s?})` -> best match near the current time + context window

> **Tip:** Bind short user intents (`"play"`, `"pause"`, `"seek 01:12:00"`, `"back 10s"`) directly to these tools.


---

## 5) The Controller: Responsibilities & Flow

`filmwatching_controller.py` maintains small state and connects your LLM to the streamer.

**State (LLM-visible via `status()`):**
- `mode`: `idle | gathering_info | fetching_assets | ready | playing | paused | stopped | error`
- `film`: `{title, year, lang}`
- `now_time_s`: current subtitle time (seconds)
- `now_index`: index of the most recent emitted subtitle
- `srt_loaded`: bool
- `playing`: bool
- `knowledge`: `{summary, reviews[], soundtrack[]}`

**Flow:**
1. **Launch** → LLM asks for *title/year/lang* (or you pass them).
2. **Set film** → controller calls your (stubbed) search pipeline for metadata, subtitle candidates, and context.
3. **Load SRT** → provide a local `.srt` path (or implement auto‑download, then call `load_srt`).
4. **Play** → controller streams subtitles in real time; `now_time_s` updates continuously.
5. **User speaks during play** → controller can resolve their text to the *nearest subtitle lines* and return a short context window.
6. **Pause/Seek/Resume** → LLM issues controls; you may need to restart `play()` with a new `start_offset` to simulate precise pausing/seeking.


---

## 6) Natural Comments During Playback

When users talk while the film is playing (“this rain scene is gorgeous”), your agent should:
1. Treat the input as **content**, not a control (unless it looks like play/pause/seek/rewind/speed).
2. Call `film.nearby_lines()` or `film.resolve_user_reference({text})`.
3. Use those lines to answer **as if at that exact moment** in the film (keep it short unless asked).

**Heuristics used in matching:**
- Jaccard overlap of normalized tokens.
- Simple substring presence bonus.
- Preference for cues **near the current time**.


---

## 7) Web Research & Subtitles (Pluggable)

The controller ships with **stubs** in `SearchPipeline`. Replace them with your integrations:

```python
class SearchPipeline:
    def get_metadata(self, title, year):
        # OMDb, TMDb, etc. Return: {title, year, runtime_min, director, ...}
        ...

    def find_subtitles(self, title, lang="en"):
        # OpenSubtitles, personal library, etc.
        # Return a list: [{name, download_url, lang}, ...]
        ...

    def summarize(self, title, year):  # 2-3 sentences
        ...
    def reviews(self, title, year):    # 1-3 bullets ("Source: gist")
        ...
    def soundtrack(self, title, year): # ["Composer", "Notable track 1", ...]
        ...
```

**Environment variables** (suggested):
- `OMDB_API_KEY` or `TMDB_API_KEY`
- `OPENSUBTITLES_API_KEY` (or session token)
- Any HTTP proxy settings you need

> **Important:** Respect rate limits and ToS. Do not distribute API keys in code.


---

## 8) Command Reference (LLM + Host)

**LLM phrases (examples):**
- “launch filmwatching mode” → ask for title/year/lang → `film.set_film` → context card
- “play” → `film.play()`
- “pause” → `film.pause()`
- “seek 01:12:00” / “back 10s” / “forward 30s” → `film.seek()` then `film.play(start_offset=returned)`
- “speed 1.25” → `film.speed(1.25)` then restart `film.play(speed=1.25, start_offset=...)`
- “offset -0.8” (subs slightly ahead/behind) → `film.offset(-0.8)` then restart `play()`
- “what’s happening now?” → `film.nearby_lines()`

**Host tool mappings (function calling JSON)** — example schemas:
```jsonc
// film.set_film
{ "title": "Spirited Away", "year": 2001, "lang": "en" }

// film.seek
{ "to": "01:12:00" }  // or a number of seconds
```


---

## 9) Example: In-App Router (pseudocode)

```python
from filmwatching_controller import FilmController

fc = FilmController()

def handle_tool(name, args):
    return getattr(fc, name)(**args)

# When LLM says "launch filmwatching mode", guide the slot-filling:
# 1) Ask for title/year/lang
# 2) handle_tool("set_film", {"title": t, "year": y, "lang": "en"})
# 3) If you have a downloader, fetch .srt and call:
#    handle_tool("load_srt", {"path": "/tmp/film.srt"})
# 4) handle_tool("play", {"warmup": 3.0})
```


---

## 10) Known Limitations & Tips

- **Pause/Resume:** The basic streamer is time‑driven and does not interrupt mid‑sleep; treat *pause* as “capture current time via `status()` and **restart** `play()` with `start_offset=<current time>`.”
- **Speed changes** also require restarting `play()`.
- **Subtitle drift:** Use `offset` (small positive/negative seconds) or re‑acquire a matching `.srt` for your cut.
- **No spoilers by default:** The roleplay card instructs the agent to avoid spoilers unless asked.
- **Accessibility:** `.srt` must be UTF‑8 (we open with `errors="ignore"`; fix or re‑encode malformed files if needed).


---

## 11) Security & Compliance

- Store API keys in environment variables; never hard‑code or log them.
- Obey license/ToS for metadata and subtitle sources.
- Do not redistribute proprietary subtitles.


---

## 12) FAQ

**Q: Can I run this without web APIs?**  
Yes. Provide your own `.srt` and skip web research (the LLM will still play and comment).

**Q: How does the LLM know I meant a control vs a comment?**  
Simple heuristics + your tool mapping. Short verbs like “play”, “pause”, “seek …”, “back 10s” map to tools; everything else is treated as commentary and resolved to nearby lines.

**Q: Can I summarize the film automatically?**  
Yes—implement `SearchPipeline.summarize` with your preferred source (and show the user the citation if your app supports it).


---

## 13) License

MIT — © You. Use freely; attribution appreciated.
