import pytest

from andaaz import quantity_rules as q


@pytest.mark.parametrize(
    "text,ingredient,expect",
    [
        ("दो कप पानी डालो", "paani (water)", (2, 2, "cup", "spoken")),
        ("ek cup doodh", "doodh (milk)", (1, 1, "cup", "spoken")),
        ("डेढ़ कप दूध", "doodh", (1.5, 1.5, "cup", "spoken")),
        ("सवा दो कप पानी", "paani", (2.25, 2.25, "cup", "spoken")),
        ("2 chhota chammach cheeni", "cheeni (sugar)", (2, 2, "tsp", "spoken")),
        ("do bade chammach ghee", "ghee", (2, 2, "tbsp", "spoken")),
        ("दो बड़े चम्मच घी", "ghee", (2, 2, "tbsp", "spoken")),
        ("1/2 cup suji", "suji", (0.5, 0.5, "cup", "spoken")),
        ("आधा कप", "milk", (0.5, 0.5, "cup", "spoken")),
        ("200 gram gajar", "gajar", (200, 200, "g", "spoken")),
    ],
)
def test_explicit_amounts(text, ingredient, expect):
    r = q.resolve(text, ingredient)
    assert r is not None
    assert (r.amount_min, r.amount_max, r.unit, r.source) == expect


def test_plain_chammach_needs_confirmation():
    r = q.resolve("do chammach cheeni", "cheeni")
    assert r.unit == "spoon" and r.needs_confirmation


def test_thoda_sa_ghee_is_rule_based_and_flagged():
    r = q.resolve("ab thoda sa ghee daalo", "ghee")
    assert r.source == "rule" and r.rule_id == "R-SMALL-FAT"
    assert (r.amount_min, r.amount_max, r.unit) == (1, 2, "tbsp")
    assert r.needs_confirmation
    assert "bada chammach" in r.display and r.display.startswith("lagbhag")
    assert r.metric == "15–30 ml"


def test_devanagari_vague_salt():
    r = q.resolve("थोड़ा सा नमक", "namak (salt)")
    assert r.rule_id == "R-SMALL-SALT" and r.unit == "tsp" and r.amount_max == 0.5


def test_vague_plus_visual_prefers_visual():
    r = q.resolve("थोड़ी सी चीनी", "cheeni (sugar)", "spoon_heaped")
    assert r.source == "visual" and r.rule_id == "V-SPOON_HEAPED-SWEETENER"
    assert r.needs_confirmation


def test_visual_only():
    r = q.resolve(None, "adrak (ginger)", "grated_small")
    assert r.source == "visual" and r.unit == "inch"


def test_mutthi_bhar():
    r = q.resolve("ek mutthi dhaniya", "dhaniya")
    assert r.unit == "handful" and r.amount_min == 1


def test_chutki_bhar_bare():
    r = q.resolve("chutki bhar haldi", "haldi")
    assert r.unit == "pinch" and r.source == "spoken"


def test_to_taste():
    r = q.resolve("namak swaad anusaar", "namak")
    assert r.display.startswith("swaad anusaar") and r.needs_confirmation


def test_count_of_whole_spice():
    r = q.resolve("do elaichi kut ke daal do", "elaichi (cardamom)")
    assert (r.amount_min, r.unit, r.source) == (2, "piece", "spoken")


def test_nothing_usable_returns_none():
    assert q.resolve("ab isko ubalne do", "chai") is None
    assert q.resolve(None, "chai", None) is None
    assert q.resolve(None, "chai", "none") is None


def test_categorise():
    assert q.categorise("Adrak (ginger)") == "aromatic"
    assert q.categorise("chai patti") == "tea"
    assert q.categorise("दूध") == "liquid"
    assert q.categorise("kuch aur") == "default"


def test_rules_table_has_unique_ids():
    ids = [r["rule_id"] for r in q.explain_rules_table()]
    assert len(ids) == len(set(ids))
