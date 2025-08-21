# realtime_film.py
# Standalone helper for "film watching in real time" with subtitles and pluggable web-search/LLM hooks.
# Drop-in ready for roleplays and LLM sessions.
#
# Key features:
# - Minimal SRT parser (no external deps).
# - Real-time subtitle streaming (speed control, offset).
# - Dependency-injection hooks for:
#     * film metadata search (e.g., OMDb or your own function)
#     * subtitle discovery (e.g., OpenSubtitles or your own function)
#     * LLM callback on each subtitle beat (prompt however you like)
#
# Usage (basic):
#     from realtime_film import load_srt, stream_srt, default_llm_print
#     entries = load_srt("/path/to/subs.srt")
#     stream_srt(entries, speed=1.0, on_line=default_llm_print)
#
# Usage (with your own LLM callback):
#     def my_llm_callback(ctx):
#         # ctx: dict with keys: index, start, end, text, now, elapsed, prev_texts
#         # Call your LLM here; e.g., send ctx["text"] as a prompt augmentation
#         print(f"[{ctx['start']:.2f}] {ctx['text']}")
#     stream_srt(entries, on_line=my_llm_callback)
#
# NOTE: This module intentionally avoids shipping API integrations to respect keys/ToS.
#       See FilmSearch stubs below to wire in OMDb/OpenSubtitles/etc.
#
# MIT License

from __future__ import annotations
import re, time, datetime
from typing import Callable, Iterable, List, Optional, Sequence, Dict, Any

TimeLike = float  # seconds

_SRT_TIME = re.compile(
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2}),?(?P<ms>\d{3})"
)
_SRT_RANGE = re.compile(
    r"^\s*(?P<start>\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(?P<end>\d{2}:\d{2}:\d{2},\d{3})"
)

def _parse_ts(ts: str) -> TimeLike:
    m = _SRT_TIME.match(ts)
    if not m:
        raise ValueError(f"Bad SRT timestamp: {ts!r}")
    h = int(m.group("h"))
    m_ = int(m.group("m"))
    s = int(m.group("s"))
    ms = int(m.group("ms"))
    return h*3600 + m_*60 + s + ms/1000.0

def load_srt(path: str) -> List[Dict[str, Any]]:
    """
    Parse a .srt file into a list of entries:
    [{index:int, start:float, end:float, text:str}, ...]
    """
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        raw = f.read()

    # Split on blank lines between blocks
    blocks = re.split(r"(?:\r?\n){2,}", raw.strip())
    entries = []
    idx = 0
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip() != ""]
        if not lines:
            continue
        # First line may be numeric index
        line0 = lines[0].strip()
        has_numeric_header = re.fullmatch(r"\d{1,6}", line0) is not None
        timing_line = lines[1].strip() if has_numeric_header and len(lines) > 1 else lines[0].strip()

        m = _SRT_RANGE.match(timing_line)
        if not m:
            # Not a valid block; skip
            continue
        start = _parse_ts(m.group("start"))
        end = _parse_ts(m.group("end"))

        text_lines = lines[2:] if has_numeric_header else lines[1:]
        text = "\n".join(text_lines).strip()
        idx += 1
        entries.append({"index": idx, "start": start, "end": end, "text": text})
    return entries

def default_llm_print(ctx: Dict[str, Any]) -> None:
    """Basic sink: print each subtitle line with timing. Replace with your LLM call."""
    print(f"[{ctx['start']:.2f}s] {ctx['text']}")

def stream_srt(
    entries: Sequence[Dict[str, Any]],
    *,
    on_line: Callable[[Dict[str, Any]], None] = default_llm_print,
    start_offset: TimeLike = 0.0,
    speed: float = 1.0,
    warmup_seconds: float = 0.0,
    history: int = 3,
) -> None:
    """
    Stream subtitle entries in (simulated) real time.
    - on_line: called on each entry with context dict
    - start_offset: skip the first `start_offset` seconds into the timeline
    - speed: 1.0 = real time, 2.0 = 2x, 0.5 = half-speed, etc.
    - warmup_seconds: delay before start (to align with your media player)
    - history: include up to N previous lines in ctx["prev_texts"]
    """
    if speed <= 0:
        raise ValueError("speed must be > 0")
    t0 = time.monotonic()
    if warmup_seconds > 0:
        time.sleep(warmup_seconds)

    # Pre-trim by start_offset
    start_idx = 0
    while start_idx < len(entries) and entries[start_idx]["end"] < start_offset:
        start_idx += 1

    prev_texts: List[str] = []
    base = time.monotonic()
    playback_start = entries[start_idx]["start"] if start_idx < len(entries) else 0.0
    # Shift so the first line fires immediately after warmup, taking speed into account.
    wall_clock_zero = time.monotonic()

    for i in range(start_idx, len(entries)):
        e = entries[i]
        # desired elapsed (scaled by speed) from our chosen zero
        desired = (e["start"] - playback_start) / speed
        now = time.monotonic()
        to_sleep = (wall_clock_zero + desired) - now
        if to_sleep > 0:
            time.sleep(to_sleep)

        ctx = {
            "index": e["index"],
            "start": e["start"],
            "end": e["end"],
            "text": e["text"],
            "elapsed": time.monotonic() - wall_clock_zero,
            "now": time.time(),
            "prev_texts": prev_texts[-history:] if history > 0 else [],
        }
        on_line(ctx)
        prev_texts.append(e["text"])

def find_first_line(entries: Sequence[Dict[str, Any]], needle: str, *, case_insensitive=True) -> Optional[int]:
    """Return index of first entry whose text contains `needle`, else None."""
    if case_insensitive:
        needle = needle.lower()
    for i, e in enumerate(entries):
        hay = e["text"].lower() if case_insensitive else e["text"]
        if needle in hay:
            return i
    return None

def estimate_offset_by_known_quote(entries: Sequence[Dict[str, Any]], quote: str, quote_time_s: float) -> float:
    """
    If you know a famous line occurs at T seconds in the cut you're watching,
    compute what start_offset you should use to sync this SRT to your playback.
    Returns the suggested start_offset (seconds).
    """
    idx = find_first_line(entries, quote)
    if idx is None:
        raise ValueError("Quote not found in subtitles; cannot estimate offset.")
    actual_srt_time = entries[idx]["start"]
    return actual_srt_time - quote_time_s

# ---------- Web search & subtitle discovery: plug-in points ----------

class FilmSearch:
    """
    Stubs you can implement or inject to fetch film metadata and subtitle sources.
    Provide your own implementations using OMDb, TMDb, OpenSubtitles, etc.
    """

    def search_metadata(self, title: str, year: Optional[int] = None) -> Dict[str, Any]:
        """
        Return metadata like {'title':..., 'year':..., 'runtime_min':..., 'imdb_id':...}
        Raise NotImplementedError by default.
        """
        raise NotImplementedError("Wire this to OMDb/TMDb/etc.")

    def search_subtitles(self, title: str, lang: str = "en") -> List[Dict[str, Any]]:
        """
        Return a list of candidate subtitle sources (e.g., [{'name':..., 'url':..., 'lang':'en'}]).
        Raise NotImplementedError by default.
        """
        raise NotImplementedError("Wire this to OpenSubtitles/etc.")

# ---------- Utility: LLM-friendly prompt helpers ----------

def format_ctx_for_prompt(ctx: Dict[str, Any]) -> str:
    """
    Compose a compact prompt snippet for an LLM.
    """
    prev = "\n".join(ctx["prev_texts"]) if ctx.get("prev_texts") else ""
    return (
        f"TIME {ctx['start']:.2f}s\n"
        + (f"PREV:\n{prev}\n" if prev else "")
        + f"LINE:\n{ctx['text']}"
    )

# ---------- Minimal CLI for quick testing ----------
if __name__ == "__main__":
    import argparse, sys
    p = argparse.ArgumentParser(description="Stream SRT in real time.")
    p.add_argument("srt", help="Path to .srt file")
    p.add_argument("--speed", type=float, default=1.0, help="Playback speed (1.0 = real time)")
    p.add_argument("--offset", type=float, default=0.0, help="Start offset seconds to skip")
    p.add_argument("--warmup", type=float, default=0.0, help="Seconds to wait before starting")
    args = p.parse_args()

    entries = load_srt(args.srt)
    print(f"Loaded {len(entries)} subtitle entries.")
    stream_srt(entries, speed=args.speed, start_offset=args.offset, warmup_seconds=args.warmup, on_line=default_llm_print)
