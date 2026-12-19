"""Turn Amazon Transcribe's JSON into short, timed segments.

Transcribe gives one entry per word (``items``) with start/end times. We group
words into phrases, breaking on punctuation, on pauses longer than
``PAUSE_BREAK`` seconds, or when a phrase gets longer than ``MAX_SEGMENT``
seconds. Each phrase keeps the exact words, so the verifier can later check
that a quote the agent used really was said, and when.
"""

from __future__ import annotations

import difflib
from typing import Any

from .quantity_rules import NUMBER_WORDS, PREFIX_MODIFIERS, normalise_text
from .schema import TranscriptSegment

PAUSE_BREAK = 0.9
MAX_SEGMENT = 8.0


def parse_transcribe_json(doc: dict[str, Any]) -> list[TranscriptSegment]:
    results = doc.get("results", {})
    items = results.get("items", [])
    segments: list[TranscriptSegment] = []
    words: list[str] = []
    confs: list[float] = []
    seg_start: float | None = None
    last_end: float | None = None

    def flush() -> None:
        nonlocal words, confs, seg_start, last_end
        if words and seg_start is not None and last_end is not None:
            text = " ".join(words)
            text = text.replace(" ,", ",").replace(" .", ".").replace(" ?", "?").replace(" ।", "।")
            segments.append(
                TranscriptSegment(
                    start=round(seg_start, 2),
                    end=round(last_end, 2),
                    text=text.strip(),
                    confidence=round(sum(confs) / len(confs), 3) if confs else None,
                )
            )
        words, confs, seg_start = [], [], None

    for item in items:
        alt = (item.get("alternatives") or [{}])[0]
        content = alt.get("content", "")
        if item.get("type") == "punctuation":
            if words:
                words.append(content)
                if content in {".", "?", "!", "।", "॥"}:
                    flush()
            continue
        start = float(item.get("start_time", 0))
        end = float(item.get("end_time", start))
        if seg_start is not None and last_end is not None:
            if start - last_end > PAUSE_BREAK or end - seg_start > MAX_SEGMENT:
                flush()
        if seg_start is None:
            seg_start = start
        words.append(content)
        try:
            confs.append(float(alt.get("confidence", 0)))
        except (TypeError, ValueError):
            pass
        last_end = end
    flush()
    return segments


def detected_language(doc: dict[str, Any]) -> str | None:
    results = doc.get("results", {})
    langs = results.get("language_identification") or []
    if langs:
        return langs[0].get("code")
    return doc.get("results", {}).get("language_code")


def window(segments: list[TranscriptSegment], start: float, end: float) -> list[TranscriptSegment]:
    return [s for s in segments if s.end >= start and s.start <= end]


def _number_tokens(text: str) -> list[str]:
    """Tokens that carry an amount. A fuzzy match may differ in spelling, never in these."""
    return sorted(t for t in text.split() if t.replace(".", "", 1).replace("/", "", 1).isdigit() or t in NUMBER_WORDS or t in PREFIX_MODIFIERS)


def find_quote(
    segments: list[TranscriptSegment], quote: str, start: float | None = None, end: float | None = None, slack: float = 20.0
) -> tuple[TranscriptSegment, str, float] | None:
    """Find where ``quote`` was said. Returns (segment, matched text, score) or None.

    Matching is on normalised text: exact substring first, then a fuzzy sliding
    window (difflib ratio) so that small differences in spelling or spacing that
    the LLM introduced while copying still match. Anything below 0.75 is treated
    as "not said", and so is any candidate whose number words differ
    ("teen cup" never matches "do cup").
    """
    q = normalise_text(quote)
    if not q:
        return None
    pool = segments
    if start is not None and end is not None:
        pool = window(segments, start - slack, end + slack) or segments
    best: tuple[TranscriptSegment, str, float] | None = None
    q_tokens = q.split()
    for seg in pool:
        text = normalise_text(seg.text)
        if q in text:
            return seg, q, 1.0
        tokens = text.split()
        n = len(q_tokens)
        for size in {max(1, n - 1), n, n + 1}:
            for i in range(0, max(1, len(tokens) - size + 1)):
                cand = " ".join(tokens[i : i + size])
                if _number_tokens(cand) != _number_tokens(q):
                    continue
                score = difflib.SequenceMatcher(None, q, cand).ratio()
                if best is None or score > best[2]:
                    best = (seg, cand, score)
    # also try against two adjacent segments joined (quote across a pause)
    for a, b in zip(pool, pool[1:]):
        joined = normalise_text(a.text + " " + b.text)
        if q in joined:
            return a, q, 1.0
    if best and best[2] >= 0.75:
        return best
    return None


def to_prompt_lines(segments: list[TranscriptSegment]) -> list[str]:
    return [f"[{fmt_t(s.start)}-{fmt_t(s.end)}] {s.text}" for s in segments]


def fmt_t(t: float) -> str:
    t = max(0, t)
    return f"{int(t // 60):02d}:{t % 60:04.1f}"
