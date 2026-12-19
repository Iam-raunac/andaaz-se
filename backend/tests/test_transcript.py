from andaaz.transcript import find_quote, window

from helpers import chai_segments


def test_segments_break_on_danda_and_keep_times():
    segs = chai_segments()
    assert len(segs) == 8
    assert segs[1].text.startswith("पहले दो कप पानी")
    assert 4.9 < segs[1].start < 5.1
    assert all(s.end > s.start for s in segs)


def test_find_quote_exact_and_fuzzy():
    segs = chai_segments()
    hit = find_quote(segs, "थोड़ा सा अदरक", 10, 20)
    assert hit and hit[2] == 1.0
    fuzzy = find_quote(segs, "थोडा सा अदरक", 10, 20)  # without nukta, as an LLM may copy it
    assert fuzzy and fuzzy[2] >= 0.75


def test_find_quote_rejects_invented():
    segs = chai_segments()
    assert find_quote(segs, "तीन चम्मच घी", 0, 80) is None


def test_window():
    segs = chai_segments()
    assert [s.start for s in window(segs, 30, 50)] == [34.0, 46.0]


def test_empty_transcript():
    from andaaz.transcript import parse_transcribe_json

    assert parse_transcribe_json({"results": {"items": []}}) == []
