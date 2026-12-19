"""Pressure-cooker rice: the dish in the final demo video.

The timeline below follows what the demo video shows (rice measured with a steel
glass into the cooker, washed at the tap, water added, lid closed, whistles,
cooker opened). The facts are the cook's (2 glass chawal for 4 people, washed about
4 times depending on how dirty the rice is, 2 glass paani, gas off after 2 seeti);
the exact Hindi wording is SYNTHETIC test data, not a transcript of the video.
"""

from andaaz import quantity_rules as q
from andaaz.schema import FrameObservation, RecipeDraft, TranscriptSegment
from andaaz.verifier import verify


def rice_segments():
    lines = [
        (2, 9, "चार लोगों के लिए दो गिलास चावल"),
        (26, 33, "चार बार धो लो, जितना चावल गंदा हो उस हिसाब से"),
        (40, 47, "अब दो गिलास पानी डालो"),
        (60, 66, "ढक्कन लगा के दो सीटी लगने के बाद गैस बंद कर देना"),
        (140, 146, "प्रेशर अपने आप निकलने दो फिर खोलो, चावल तैयार"),
    ]
    return [TranscriptSegment(start=a, end=b, text=t, confidence=0.9) for a, b, t in lines]


def rice_frames():
    rows = [
        (4, "chawal (rice)", "measuring rice with steel glass", "glass_full"),
        (30, "chawal (rice)", "washing rice under tap", "none"),
        (44, "paani (water)", "pouring water from steel glass", "glass_full"),
        (62, None, "closing pressure cooker lid", "none"),
        (76, None, "steam coming from cooker whistle", "none"),
        (144, "chawal (rice)", "opening cooker, rice is cooked", "none"),
    ]
    return [FrameObservation(t=t, key=f"work/r/frames/{i:04d}.jpg", ingredient=ing, action=a,
                             vessel="pressure cooker", hand_quantity_hint=h, confidence=0.8)
            for i, (t, ing, a, h) in enumerate(rows)]


def rice_draft(water_phrase="दो गिलास पानी"):
    return RecipeDraft(**{
        "title": "Pressure Cooker Rice (cooker wale chawal)",
        "summary": "Fluffy home-style rice in a pressure cooker",
        "servings_phrase": "चार लोगों के लिए",
        "steps": [
            {"title": "Measure the rice", "instruction": "Measure the rice with a steel glass and put it in the cooker.", "cue": None,
             "start_t": 0, "end_t": 20, "evidence_frame_t": 4,
             "additions": [{"ingredient": "Rice (chawal)", "phrase_heard": "दो गिलास चावल", "visual_hint": "glass_full", "hint_frame_t": 4}]},
            {"title": "Wash the rice", "instruction": "Wash the rice under the tap, about 4 times (\"jitna ganda utni baar\").", "cue": "The wash water runs almost clear",
             "start_t": 24, "end_t": 36, "evidence_frame_t": 30, "additions": []},
            {"title": "Add water", "instruction": "Add water to the washed rice.", "cue": None,
             "start_t": 38, "end_t": 58, "evidence_frame_t": 44,
             "additions": [{"ingredient": "Water (paani)", "phrase_heard": water_phrase, "visual_hint": "glass_full", "hint_frame_t": 44}]},
            {"title": "Cook for 2 whistles", "instruction": "Close the lid and put the cooker on the gas.", "cue": "Turn the gas off after the second whistle",
             "start_t": 59, "end_t": 130, "evidence_frame_t": 76, "flame": "medium",
             "duration_phrase": "दो सीटी लगने के बाद गैस बंद", "additions": []},
            {"title": "Open the cooker", "instruction": "Let the pressure drop by itself, then open.", "cue": "Grains are soft and separate",
             "start_t": 138, "end_t": 160, "evidence_frame_t": 144, "additions": []},
        ],
    })


def test_grain_category_and_glass():
    assert q.categorise("Chawal (rice)") == "grain"
    assert q.categorise("Arhar dal") == "grain"
    assert q.categorise("dalchini") == "whole_spice"  # "dal" must not match inside dalchini
    r = q.resolve("दो गिलास चावल", "chawal")
    assert (r.amount_min, r.unit, r.source) == (2, "glass", "spoken") and not r.needs_confirmation
    r = q.resolve("थोड़ा सा चावल", "chawal")
    assert (r.amount_min, r.amount_max, r.unit) == (0.5, 1, "katori") and r.needs_confirmation
    assert q.resolve(None, "chawal", "two_glasses").amount_min == 2


def test_finger_and_ratio_phrases():
    r = q.resolve("ek ungli upar tak paani", "paani")
    assert (r.amount_min, r.unit) == (1, "finger") and "ungli" in r.display
    r = q.resolve("chawal se dugna paani", "paani (water)")
    assert (r.amount_min, r.unit, r.rule_id) == (2, "times", "S-RATIO")
    assert q.resolve("डेढ़ गुना पानी", "पानी").amount_min == 1.5


def test_whistles():
    assert q.parse_whistles("ढक्कन लगा के तीन सीटी आने दो") == 3
    assert q.parse_whistles("2 seeti") == 2
    assert q.parse_whistles("ek do teen") is None
    assert q.parse_whistles("सीटी आने दो") is None


def test_rice_recipe_end_to_end():
    r = verify(rice_draft(), "22222222-2222-2222-2222-222222222222", rice_segments(), rice_frames(), 162.0)
    rice = r.steps[0].additions[0].quantity
    assert rice.display == "2 glass" and rice.source == "spoken"
    water = r.steps[2].additions[0].quantity
    assert (water.amount_min, water.unit, water.source) == (2, "glass", "spoken") and not water.needs_confirmation
    assert water.evidence_quote == "अब दो गिलास पानी डालो"
    assert r.steps[3].whistles == 2 and r.steps[3].duration_hint == "ढक्कन लगा के दो सीटी लगने के बाद गैस बंद कर देना"
    # every step shows what was heard next to what was seen
    assert r.steps[2].heard[0]["text"] == "अब दो गिलास पानी डालो" and r.steps[2].seen["text"] == "pouring water from steel glass"
    assert r.steps[2].seen["t"] == 44 and r.steps[2].heard[0]["t"] == 40
    assert r.servings_hint == "चार लोगों के लिए दो गिलास चावल"
    assert [i.ingredient for i in r.ingredients] == ["Rice (chawal)", "Water (paani)"]


def _segments_with(water_line):
    segs = rice_segments()
    segs[2] = TranscriptSegment(start=40, end=47, text=water_line, confidence=0.9)
    return segs


def test_ratio_scaled_from_rice_measure():
    # other families say it as a ratio: "barabar paani" after "do gilaas chawal" -> 2 glass
    r = verify(rice_draft("बराबर पानी"), "22222222-2222-2222-2222-222222222222",
               _segments_with("चावल जितना, बराबर पानी"), rice_frames(), 162.0)
    water = r.steps[2].additions[0].quantity
    assert (water.amount_min, water.unit, water.rule_id, water.source) == (2, "glass", "S-RATIO-SCALED", "spoken")
    r = verify(rice_draft("दुगना पानी"), "22222222-2222-2222-2222-222222222222",
               _segments_with("चावल से दुगना पानी"), rice_frames(), 162.0)
    assert r.steps[2].additions[0].quantity.amount_min == 4


def test_ratio_without_grain_measure_is_flagged():
    d = rice_draft("दुगना पानी")
    d.steps[0].additions = []
    r = verify(d, "22222222-2222-2222-2222-222222222222", _segments_with("चावल से दुगना पानी"), rice_frames(), 162.0)
    water = r.steps[2].additions[0].quantity
    assert water.unit == "times" and water.needs_confirmation
    assert any(f.code == "CONFIRM_QUANTITY" for f in r.steps[2].flags)
