# filmwatching_controller.py
"""
Glue code to pair an LLM (roleplay mode) with realtime_film.py.

- Exposes a simple command router (launch/set_film/play/pause/seek/speed/offset/status).
- Tracks "now" index/time during streaming.
- Detects when user utterances during play likely reference the current moment and provides
  nearby subtitle context for the LLM.
- Stubs for film metadata + subtitle search are provided; plug in your own services.

Run a quick manual test:
    python filmwatching_controller.py --srt path/to/file.srt --auto-play
"""

from __future__ import annotations
import argparse, threading, time, re, os, json
from typing import Optional, Dict, Any, List, Tuple

# Assumes realtime_film.py is placed next to this file or importable on PYTHONPATH
from realtime_film import load_srt, stream_srt, format_ctx_for_prompt

# ---------- Simple fuzzy search utilities (no third-party deps) ----------
def _normalize(t: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", t.lower())

def _jaccard(a: List[str], b: List[str]) -> float:
    A, B = set(a), set(b)
    if not A and not B: return 1.0
    if not A or not B: return 0.0
    return len(A & B) / len(A | B)

def _contains_ratio(a: str, b: str) -> float:
    # Heuristic: if a shorter sequence appears in the longer, give a bonus.
    if not a or not b: return 0.0
    longer, shorter = (a, b) if len(a) >= len(b) else (b, a)
    return 1.0 if shorter in longer else 0.0

class SrtIndex:
    def __init__(self, entries: List[Dict[str,Any]]):
        self.entries = entries

    def nearest_by_time(self, t: float, window_s: float = 10.0) -> List[Tuple[int, Dict[str,Any]]]:
        out = []
        for i, e in enumerate(self.entries):
            # mid-point of cue
            mid = (e["start"] + e["end"]) * 0.5
            if abs(mid - t) <= window_s:
                out.append((i, e))
        return out

    def search_text_near(self, query: str, t: float, window_s: float = 30.0) -> Optional[Tuple[int, Dict[str,Any], float]]:
        # Look near t first, then fallback to global
        cand = self.nearest_by_time(t, window_s)
        if not cand:
            cand = list(enumerate(self.entries))
        qn = _normalize(query)
        best = (None, None, -1.0)
        for i, e in cand:
            tn = _normalize(e["text"])
            score = 0.7 * _jaccard(qn, tn) + 0.3 * _contains_ratio(e["text"].lower(), query.lower())
            if score > best[2]:
                best = (i, e, score)
        idx, ent, score = best
        if idx is None: return None
        return idx, ent, score

# ---------- Search stubs (plug in your own networks/tools) ----------
class SearchPipeline:
    def __init__(self):
        pass

    def get_metadata(self, title: str, year: Optional[int]) -> Dict[str,Any]:
        # TODO: Wire to OMDb/TMDb; placeholder:
        return {"title": title, "year": year, "runtime_min": None, "director": None}

    def find_subtitles(self, title: str, lang: str = "en") -> List[Dict[str,Any]]:
        # TODO: Wire to OpenSubtitles; return list of dicts with 'name' and 'download_url'
        return []

    def summarize(self, title: str, year: Optional[int]) -> str:
        # TODO: Web research; small paragraph
        return ""

    def reviews(self, title: str, year: Optional[int]) -> List[str]:
        # TODO: Web research; 1-3 bullet gists
        return []

    def soundtrack(self, title: str, year: Optional[int]) -> List[str]:
        # TODO: Web research; composer + highlights
        return []

# ---------- Controller ----------
class FilmController:
    def __init__(self):
        self.mode = "idle"
        self.film = {"title": None, "year": None, "lang": "en"}
        self.entries: Optional[List[Dict[str,Any]]] = None
        self.srt_path: Optional[str] = None
        self.index: Optional[SrtIndex] = None
        self.now_index: Optional[int] = None
        self.now_time_s: float = 0.0
        self.is_playing = False
        self._thread: Optional[threading.Thread] = None
        self._stop_flag = False
        self.pipeline = SearchPipeline()

        # Knowledge
        self.knowledge = {"summary":"", "reviews":[], "soundtrack":[]}

    # ---- LLM-visible actions ----
    def set_film(self, title: str, year: Optional[int], lang: str = "en") -> Dict[str,Any]:
        self.mode = "gathering_info"
        self.film = {"title": title, "year": year, "lang": lang}

        meta = self.pipeline.get_metadata(title, year)
        # Optionally auto-fetch SRT here and save to path; for now just store suggestions
        subs = self.pipeline.find_subtitles(title, lang)

        self.knowledge["summary"]   = self.pipeline.summarize(title, year)
        self.knowledge["reviews"]   = self.pipeline.reviews(title, year)
        self.knowledge["soundtrack"]= self.pipeline.soundtrack(title, year)

        self.mode = "ready"
        return {"status":"ok", "metadata": meta, "subtitle_candidates": subs, "knowledge": self.knowledge}

    def load_srt(self, path: str) -> Dict[str,Any]:
        self.entries = load_srt(path)
        self.index = SrtIndex(self.entries)
        self.srt_path = path
        return {"status":"ok", "entries": len(self.entries)}

    def play(self, speed: float = 1.0, start_offset: float = 0.0, warmup: float = 0.0) -> Dict[str,Any]:
        if not self.entries:
            return {"status":"error", "message":"No SRT loaded."}
        if self.is_playing:
            return {"status":"ok", "message":"Already playing."}

        self.is_playing = True
        self._stop_flag = False

        # compute baseline start index by offset
        start_idx = 0
        if start_offset > 0:
            for i, e in enumerate(self.entries):
                if e["end"] >= start_offset:
                    start_idx = i
                    break

        def on_line(ctx):
            self.now_time_s = ctx["start"]
            self.now_index = ctx["index"]
            # Here is where you'd call back into your LLM if you want auto-commentary.
            # print(f"[{ctx['start']:.2f}] {ctx['text']}")

        def run():
            try:
                # remake entries view with offset by skipping
                from realtime_film import stream_srt
                stream_srt(self.entries, on_line=on_line, speed=speed, start_offset=start_offset, warmup_seconds=warmup)
            finally:
                self.is_playing = False

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        self.mode = "playing"
        return {"status":"ok", "message":"Playing."}

    def pause(self) -> Dict[str,Any]:
        if not self.is_playing:
            return {"status":"ok", "message":"Already paused."}
        # Cooperative stop: easiest is to set stop flag & replace stream with a check—
        # In our minimal stream, we can't interrupt sleep cleanly without extra wiring.
        # Workaround: set a tiny speed to let it exit sooner, or instruct user to relaunch with offset later.
        # For simplicity here, we reinitialize play at the last known time.
        self.is_playing = False
        self.mode = "paused"
        return {"status":"ok", "message":"Paused (resume by play with start_offset=current time)."}

    def status(self) -> Dict[str,Any]:
        return {
            "mode": self.mode,
            "film": self.film,
            "srt_loaded": bool(self.entries),
            "now_time_s": self.now_time_s,
            "now_index": self.now_index,
            "playing": self.is_playing,
        }

    def seek(self, to: str | int | float) -> Dict[str,Any]:
        # Return suggested start_offset for the next play()
        if isinstance(to, (int, float)):
            new_t = max(0.0, float(to))
        else:
            m = re.fullmatch(r"(\d{1,2}):(\d{2}):(\d{2})", to.strip())
            if not m:
                return {"status":"error", "message":"format HH:MM:SS or +/-seconds."}
            h, m_, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
            new_t = h*3600 + m_*60 + s
        self.now_time_s = new_t
        return {"status":"ok", "start_offset": new_t}

    def speed(self, rate: float) -> Dict[str,Any]:
        # No live respeed without re-running; return plan
        return {"status":"ok", "message":"Restart play() with new speed.", "speed": rate}

    def offset(self, seconds: float) -> Dict[str,Any]:
        # Return plan to adjust offset on next play()
        return {"status":"ok", "message":"Restart play() with adjusted start_offset.", "offset": seconds}

    # ---- Assistance for "user references current moment" ----
    def nearby_lines(self, window_s: float = 10.0) -> List[Dict[str,Any]]:
        if not self.index: return []
        out = []
        for i, e in self.index.nearest_by_time(self.now_time_s, window_s):
            out.append({"index": i, "start": e["start"], "end": e["end"], "text": e["text"]})
        return out

    def resolve_user_reference(self, text: str, window_s: float = 30.0) -> Dict[str,Any]:
        if not self.index:
            return {"status":"error", "message":"No SRT index."}
        found = self.index.search_text_near(text, self.now_time_s, window_s)
        if not found:
            return {"status":"miss"}
        idx, ent, score = found
        # Provide a small context window
        ctx = []
        for j in range(max(0, idx-2), min(len(self.index.entries), idx+3)):
            e = self.index.entries[j]
            ctx.append({"i": j, "t": [e["start"], e["end"]], "text": e["text"]})
        return {"status":"ok", "match_index": idx, "match": ent, "score": score, "context_window": ctx}


# ---------- Minimal CLI demo ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--srt", help="Path to SRT (optional)")
    ap.add_argument("--auto-play", action="store_true")
    args = ap.parse_args()

    fc = FilmController()
    if args.srt:
        print(fc.load_srt(args.srt))
    print(fc.set_film("Example Film", 2020))
    if args.auto_play and args.srt:
        print(fc.play(warmup=1.0))
        time.sleep(3)
        print("Nearby:", fc.nearby_lines())
        print(fc.pause())

if __name__ == "__main__":
    main()
