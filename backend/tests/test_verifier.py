from andaaz.verifier import verify

from helpers import chai_draft, chai_frames, chai_segments


def run(draft, flags=None):
    return verify(draft, "11111111-1111-1111-1111-111111111111", chai_segments(), chai_frames(), 80.0, flags)


def test_quantities_come_only_from_rules():
    r = run(chai_draft())
    water = r.steps[0].additions[0].quantity
    assert (water.amount_min, water.unit, water.source) == (2, "cup", "spoken")
    assert not water.needs_confirmation
    assert "पानी" in water.evidence_quote  # transcript's own words

    ginger = r.steps[1].additions[0].quantity
    assert ginger.source == "visual" and ginger.needs_confirmation  # "thoda sa" + grated_small

    tea = r.steps[2].additions[0].quantity
    assert tea.unit == "spoon" and tea.needs_confirmation  # plain chammach: tsp or tbsp?

    sugar = r.steps[3].additions[0].quantity
    assert sugar.rule_id == "V-SPOON_HEAPED-SWEETENER"

    milk = r.steps[4].additions[0].quantity
    assert (milk.amount_min, milk.unit) == (1, "cup")


def test_invented_quote_is_rejected_and_flagged():
    d = chai_draft()
    d.steps[0].additions[0].phrase_heard = "तीन कप पानी"  # never said
    d.steps[0].additions[0].visual_hint = None
    r = run(d)
    q = r.steps[0].additions[0].quantity
    assert q.source == "none" and q.amount_min is None
    codes = [f.code for f in r.steps[0].flags]
    assert "QUOTE_NOT_FOUND" in codes and "CONFIRM_QUANTITY" in codes
    assert r.stats["quotes_rejected"] == 1


def test_hint_not_seen_is_rejected():
    d = chai_draft()
    d.steps[3].additions[0].visual_hint = "pour_long"  # Nova never reported this
    r = run(d)
    assert any(f.code == "HINT_NOT_SEEN" for f in r.steps[3].flags)
    assert r.steps[3].additions[0].quantity.source == "rule"  # falls back to the "thodi si" rule


def test_evidence_frame_snapped_and_moved_into_step():
    d = chai_draft()
    d.steps[4].evidence_frame_t = 5  # far outside 57-78
    r = run(d)
    assert 57 - 8 <= r.steps[4].evidence_frame_t <= 78 + 8
    assert any(f.code == "FRAME_MOVED" for f in r.steps[4].flags)


def test_agent_flags_and_missing_cue():
    r = run(chai_draft(), {0: [{"reason": "Paani do cup ya teen?", "frame_t": 8}]})
    codes = [f.code for f in r.steps[0].flags]
    assert "AGENT_UNSURE" in codes and "NO_CUE" in codes


def test_ingredient_list_and_stats():
    r = run(chai_draft())
    assert [i.ingredient for i in r.ingredients][:2] == ["Paani (water)", "Adrak (ginger)"]
    assert r.stats["open_flags"] == r.open_flag_count() > 0
    assert r.steps[0].evidence_frame_key == "work/r/frames/0003.jpg"
