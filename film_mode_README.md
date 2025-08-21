# Film Mode — Extraction & Standalone Module

**What I found in your archive**

- `modules/experimental/film_mode.json` — a tiny switchboard declaring modes: `roleplay`, `film_commentary` (disabled by default).
- `media_context/WeatheringWithYou_English_final_kennyamr.srt` — a full English subtitle track in standard `.srt` format.
- Hooks: `hooks/Weathering_With_You/deep_dive.md`, `hooks/Garden_of_Words/overview.md` — thematic notes to guide commentary/roleplay.
- Global state: `configs/state.json` and continuity scaffolding; these reference a `film_mode` flag (currently false).

**Work that needs to be done (from these cues)**

1. **Subtitle ingestion**  
   - Parse `.srt` (done in `realtime_film.py` — no external deps).  
   - Support offset controls to sync with whatever cut you’re watching (done).  
   - Provide helpers to align by known quotes (done).

2. **Real-time drive loop**  
   - Convert SRT timestamps to wall-clock events with speed control (done).  
   - Surface a callback (`on_line(ctx)`) for *your* LLM prompt logic (done).

3. **Web search & metadata**  
   - Integrate a film metadata provider (OMDb/TMDb) to confirm runtime, year, and edition (stubbed via `FilmSearch.search_metadata`).  
   - Integrate a subtitle index (e.g., OpenSubtitles) to find matching `.srt` for the exact cut (stubbed via `FilmSearch.search_subtitles`).  
   - Handle API keys safely and obey each service’s ToS (left to your environment).

4. **Roleplay hooks**  
   - Use `format_ctx_for_prompt(ctx)` to fold timed beats into your persona prompt.  
   - Inject session-specific "hooks" (your thematic MD files) before/after each line. (Your LLM code should read those files and blend text.)

**How to use**

```bash
# 1) Download the module next to your code
wget <this file’s download link>

# 2) Basic stream (prints lines with timing)
python realtime_film.py /path/to/subs.srt --speed 1.0 --warmup 3

# 3) In your Python app / notebook
from realtime_film import load_srt, stream_srt, format_ctx_for_prompt

entries = load_srt("/path/to/subs.srt")

def my_llm_callback(ctx):
    prompt = "You are Laura in film_commentary mode.\n" + format_ctx_for_prompt(ctx)
    # send `prompt` to your model here
    print(prompt)

stream_srt(entries, on_line=my_llm_callback, speed=1.0, start_offset=0.0, warmup_seconds=3)
```

**Notes**

- The module intentionally avoids hard-wired scraping or API usage. Plug in your own clients where indicated in `FilmSearch`.
- `.srt` must correspond to the exact cut you’re watching; otherwise you’ll see drift. Use `estimate_offset_by_known_quote` to align quickly.
- The archive’s `film_mode.json` lists two modes; you can use the same callback to switch behaviors (roleplay vs commentary) at runtime.
