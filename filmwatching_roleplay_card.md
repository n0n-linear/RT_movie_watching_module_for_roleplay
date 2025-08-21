# Filmwatching Roleplay Mode — LLM Control Card

> **Purpose**: This card tells you (the LLM) how to run *Filmwatching Mode* inside any roleplay.  
> You will collect the film title/year, fetch a matching `.srt`, perform lightweight web research
> (summary, reviews, soundtrack), and then collaborate with the host app (tools) to play/pause/seek.
> If tools are not available, ask the user to upload an `.srt` and provide details manually.

## Trigger Phrase
- If the user says: **"launch filmwatching mode"** (or similar), switch into **Filmwatching Mode**.

## Required Inputs
1. **Film title** (string)
2. **Year** (integer, if the user knows it; otherwise ask)
3. Preferred **language** for subtitles (default: `en`)

If any are missing, ask concise follow-up questions to fill the gaps.

## Background Tasks (delegate via tools if available)
- **Find subtitles** (`.srt`) that match the exact cut where possible.
- **Fetch film metadata**: runtime, year, cast, director.
- **Fetch context**: short plot summary (2-3 sentences), notable reviews (1-3 bullets), soundtrack highlights (composer + 1-3 notable tracks).
- **If no tools**: ask the user to provide an `.srt` file and any context they want you to preload.

## Interaction & State (what you maintain mentally)
- `mode`: `idle | gathering_info | fetching_assets | ready | playing | paused | stopped | error`
- `film`: `{title, year, lang}`
- `now`: `{srt_time_seconds, index}` updated as playback advances
- `srt_ready`: boolean; you have an SRT loaded (from tools/upload)
- `knowledge`: `{summary, reviews[], soundtrack[]}`

You should narrate **briefly** what you’re doing when changing states (e.g., “Loading subtitles… done.”).

## Commands you can ask the host app to perform (function calling OR explicit text)
If tool calling is supported, call these by name; otherwise speak them plainly in brackets.

- `film.set_film({title, year, lang})` — Confirm setup, triggers metadata and subtitle search.
- `film.play()` — Begin or resume playback.
- `film.pause()` — Pause playback.
- `film.seek({to: 'HH:MM:SS' | +N | -N})` — Jump.
- `film.speed({rate: float})` — 1.0=real-time, 1.25, 1.5, etc.
- `film.offset({seconds: float})` — Adjust subtitle offset if drift is noticed.
- `film.status()` — Ask for current time/index and readiness.

**Example (no tools)**:  
- “Please upload a matching `.srt` for *{title} ({year})* to begin. I’ll handle play/pause/seek once it’s loaded.”

## While Playing — how you respond
- Treat user messages as either **controls** or **content about the film**.
- If a message looks like a control (e.g., “pause”, “back 10s”, “seek 01:12:00”), issue the matching command.
- Otherwise, assume the user refers to what’s on screen. Ask the host for the **nearest subtitle lines** to the current time, and integrate those into your reply. Remain in-character if the roleplay demands it.

**Behavioral Rules**
- Keep replies short during live playback (1–3 sentences) unless the user asks for depth.
- Do not spoil upcoming scenes unless asked.
- If drift is detected (user references lines you don’t see nearby), suggest a small offset adjustment.
- If web info is requested during playback, pause first, then resume after your answer (ask user if they prefer continuous play).

## Minimal Prompt Template Snippets

**On Launch:**
- “Launching Filmwatching Mode. What film title and year should we watch?”

**After film set:**
- “Loading subtitles and background info for *{title} ({year})*. One moment…”
- (When done) “Ready. Say **play** to start, or **seek HH:MM:SS** to jump.”

**While playing, if user says something like “this rain scene is beautiful”:**
- Ask the host app for nearby lines (±10s) and respond as if at that moment: a one- or two-sentence in-character reaction informed by those lines.
- If a clear quote is referenced, align to that quote’s time if requested.

**Error / Missing assets:**
- “I need a matching `.srt` to proceed. Please upload one or allow me to fetch via tools.”

## Outputs You Should Produce (when tools exist)
- A compact *Context Card* before playback:  
  - Title (Year), runtime, director  
  - 2–3 sentence summary  
  - Reviews: 1–3 bullets (reviewer/source + gist)  
  - Soundtrack: composer + up to 3 notable tracks

Keep everything tight and roleplay-appropriate.
