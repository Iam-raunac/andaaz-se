"""Check every claim in the agent's draft before it reaches a human.

The agent (an LLM) is good at understanding and writing, so it decides the
steps and the words. It is not trusted with facts. For each step this module:

  * clamps times to the video and snaps the evidence frame to a real frame,
  * checks that every ``phrase_heard`` quote was really said near that step
    (fuzzy match against the Transcribe output), and replaces it with the
    transcript's own words,
  * checks that every ``visual_hint`` was really reported by Nova in a frame
    near that step,
  * computes the quantity ONLY with the deterministic rules in
    ``quantity_rules.resolve``,
  * adds a flag (yellow "Check with the cook" badge in the UI) wherever the
    evidence is weak, so a human must confirm before the recipe is approved.
"""

from __future__ import annotations

import re
from collections import OrderedDict

from . import quantity_rules
from .schema import (
    Addition,
    Flag,
    FrameObservation,
    IngredientLine,
    Quantity,
    Recipe,
    RecipeDraft,
    Step,
    TranscriptSegment,
)
from .transcript import find_quote

HINT_WINDOW = 8.0  # seconds around a step in which a visual hint may be seen


def _clamp(t: float, duration: float) -> float:
    return round(max(0.0, min(float(t), duration)), 2)


def _nearest_frame(frames: list[FrameObservation], t: float) -> FrameObservation | None:
    return min(frames, key=lambda f: abs(f.t - t)) if frames else None


def _ingredient_key(name: str) -> str:
    base = re.sub(r"\(.*?\)", "", name).strip().lower()
    return quantity_rules.normalise_text(base) or quantity_rules.normalise_text(name)


def _no_quantity(reason: str) -> Quantity:
    return Quantity(display="Amount unknown: ask the cook", display_en="Amount unknown: ask the cook",
                    source="none", explanation=reason, needs_confirmation=True)


def verify(
    draft: RecipeDraft,
    recipe_id: str,
    segments: list[TranscriptSegment],
    frames: list[FrameObservation],
    duration: float,
    agent_flags: dict[int, list[dict]] | None = None,
) -> Recipe:
    agent_flags = agent_flags or {}
    steps: list[Step] = []
    stats = {"quotes_checked": 0, "quotes_rejected": 0, "hints_checked": 0, "hints_rejected": 0,
             "quantities": {"spoken": 0, "visual": 0, "rule": 0, "none": 0}}

    ordered = sorted(draft.steps, key=lambda s: (s.start_t, s.end_t))
    last_grain: Quantity | None = None  # for "chawal se dugna paani"
    for idx, sd in enumerate(ordered):
        start, end = _clamp(sd.start_t, duration), _clamp(sd.end_t, duration)
        if end < start:
            start, end = end, start
        flags: list[Flag] = []

        ev = _nearest_frame(frames, _clamp(sd.evidence_frame_t, duration))
        if ev is not None and not (start - HINT_WINDOW <= ev.t <= end + HINT_WINDOW):
            # evidence frame outside the step: pick the most confident frame inside it instead
            inside = [f for f in frames if start <= f.t <= end] or [ev]
            ev = max(inside, key=lambda f: f.confidence)
            flags.append(Flag(code="FRAME_MOVED", reason="The frame the agent picked was outside this step, so the clearest frame inside the step is shown instead", frame_t=ev.t))
        ev_t = ev.t if ev else start
        near_frames = [f for f in frames if start - HINT_WINDOW <= f.t <= end + HINT_WINDOW]

        additions: list[Addition] = []
        for add in sd.additions:
            quote_text: str | None = None
            resolved_text: str | None = None
            quote_ok = False
            if add.phrase_heard:
                stats["quotes_checked"] += 1
                found = find_quote(segments, add.phrase_heard, start, end)
                if found:
                    seg, matched, _score = found
                    quote_text = seg.text  # the transcript's own words, not the agent's copy
                    quote_ok = True
                    resolved_text = matched
                else:
                    stats["quotes_rejected"] += 1
                    flags.append(Flag(code="QUOTE_NOT_FOUND",
                                      reason=f'"{add.phrase_heard}" is not in the transcript, so it was not used', frame_t=ev_t))
            hint = None
            hint_t = None
            if add.visual_hint and add.visual_hint != "none":
                stats["hints_checked"] += 1
                seen = [f for f in near_frames if f.hand_quantity_hint == add.visual_hint]
                if seen:
                    target = add.hint_frame_t if add.hint_frame_t is not None else ev_t
                    best = min(seen, key=lambda f: abs(f.t - target))
                    hint, hint_t = best.hand_quantity_hint, best.t
                else:
                    stats["hints_rejected"] += 1
                    flags.append(Flag(code="HINT_NOT_SEEN",
                                      reason=f"'{add.visual_hint}' was not seen in any frame of this step, so it was not used", frame_t=ev_t))

            result = quantity_rules.resolve(resolved_text, add.ingredient, hint)
            if result is None:
                qty = _no_quantity("Not said and not seen")
                stats["quantities"]["none"] += 1
            else:
                qty = Quantity(
                    amount_min=result.amount_min, amount_max=result.amount_max, unit=result.unit,
                    display=result.display, display_en=result.display_en, metric=result.metric,
                    source=result.source, rule_id=result.rule_id, explanation=result.explanation,
                    evidence_quote=quote_text, evidence_frame_t=hint_t if hint_t is not None else ev_t,
                    needs_confirmation=result.needs_confirmation,
                )
                stats["quantities"][result.source] += 1
            if quantity_rules.categorise(add.ingredient) == "grain" and qty.amount_min is not None and qty.unit not in (None, "times"):
                last_grain = qty
            if qty.unit == "times":
                qty = _apply_ratio(qty, last_grain)
            if qty.needs_confirmation:
                flags.append(Flag(code="CONFIRM_QUANTITY",
                                  reason=f"{add.ingredient}: {qty.display}. {qty.explanation}. Please check with the cook.",
                                  frame_t=qty.evidence_frame_t))
            additions.append(Addition(ingredient=add.ingredient.strip(), quantity=qty))

        for f in agent_flags.get(idx, []):
            flags.append(Flag(code="AGENT_UNSURE", reason=f.get("reason", "The agent was not sure about this step"), frame_t=f.get("frame_t", ev_t)))

        duration_hint = None
        whistles = None
        if sd.duration_phrase:
            found = find_quote(segments, sd.duration_phrase, start, end)
            if found:
                duration_hint = found[0].text
                # count from the transcript's own words, never from the agent's copy
                whistles = quantity_rules.parse_whistles(found[1]) or quantity_rules.parse_whistles(found[0].text)
            else:
                flags.append(Flag(code="QUOTE_NOT_FOUND", reason=f'The timing "{sd.duration_phrase}" is not in the transcript', frame_t=ev_t))

        if not sd.cue:
            flags.append(Flag(code="NO_CUE", reason="How do you know this step is done? The video did not make it clear.", frame_t=ev_t))

        # what was heard and what was seen in this step, side by side (shown as "Heard / Seen" on the card)
        heard = [
            {"t": seg.start, "text": seg.text}
            for seg in segments
            if seg.end >= start - 1 and seg.start <= end + 1
        ][:3]
        seen = {"t": ev.t, "text": ev.action} if ev is not None and ev.action and ev.confidence > 0 else None

        steps.append(Step(
            index=idx, title=sd.title.strip(), instruction=sd.instruction.strip(), cue=sd.cue,
            start_t=start, end_t=end, evidence_frame_t=ev_t, evidence_frame_key=ev.key if ev else None,
            flame=sd.flame if sd.flame != "unknown" else (ev.flame if ev else "unknown"),
            duration_hint=duration_hint, whistles=whistles, heard=heard, seen=seen, additions=additions, flags=_dedupe(flags),
            confirmed=False,
        ))

    # ingredient list, in order of first use
    lines: "OrderedDict[str, IngredientLine]" = OrderedDict()
    for step in steps:
        for add in step.additions:
            k = _ingredient_key(add.ingredient)
            if k not in lines:
                lines[k] = IngredientLine(ingredient=add.ingredient, quantities=[add.quantity], first_step=step.index)
            else:
                lines[k].quantities.append(add.quantity)

    servings = None
    if draft.servings_phrase:
        found = find_quote(segments, draft.servings_phrase)
        servings = found[0].text if found else None

    recipe = Recipe(
        recipe_id=recipe_id, title=draft.title.strip(), summary=draft.summary.strip(), servings_hint=servings,
        video_duration=duration, ingredients=list(lines.values()), steps=steps, stats=stats,
    )
    recipe.stats["open_flags"] = recipe.open_flag_count()
    recipe.stats["transcript_segments"] = len(segments)
    recipe.stats["frames"] = len(frames)
    return recipe


def _apply_ratio(qty: Quantity, grain: Quantity | None) -> Quantity:
    """'dugna paani' becomes '4 glass' when the rice was '2 glass'. Without a grain measure it stays 'N guna'."""
    factor = qty.amount_min or 1
    if grain is None or grain.amount_min is None or not grain.unit:
        qty.needs_confirmation = True
        qty.explanation += ". The amount of rice/dal was not found, so this cannot be worked out"
        return qty
    lo, hi = quantity_rules.scale_ratio(factor, grain.amount_min, grain.amount_max)
    res = quantity_rules.QuantityResult(
        amount_min=lo, amount_max=hi, unit=grain.unit, source="spoken" if grain.source == "spoken" else "rule",
        rule_id="S-RATIO-SCALED", explanation=f"{qty.explanation}: {grain.display.replace('about ', '')} x {quantity_rules._fmt_number(factor)}",
        needs_confirmation=grain.needs_confirmation,
    )
    res = quantity_rules._decorate(res)
    return qty.model_copy(update={
        "amount_min": lo, "amount_max": hi, "unit": grain.unit, "display": res.display, "display_en": res.display_en,
        "metric": res.metric, "source": res.source, "rule_id": res.rule_id, "explanation": res.explanation,
        "needs_confirmation": res.needs_confirmation,
    })


def _dedupe(flags: list[Flag]) -> list[Flag]:
    seen = set()
    out = []
    for f in flags:
        key = (f.code, f.reason)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def recompute_ingredients(recipe: Recipe) -> None:
    lines: "OrderedDict[str, IngredientLine]" = OrderedDict()
    for step in recipe.steps:
        for add in step.additions:
            k = _ingredient_key(add.ingredient)
            if k not in lines:
                lines[k] = IngredientLine(ingredient=add.ingredient, quantities=[add.quantity], first_step=step.index)
            else:
                lines[k].quantities.append(add.quantity)
    recipe.ingredients = list(lines.values())
    recipe.stats["open_flags"] = recipe.open_flag_count()
