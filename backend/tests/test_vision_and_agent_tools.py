import json

from andaaz.agent import AgentSession, build_prompt
from andaaz.vision import build_messages, parse_observations

from helpers import chai_frames, chai_segments

FRAMES = [{"t": 0.0, "key": "a.jpg"}, {"t": 2.0, "key": "b.jpg"}, {"t": 4.0, "key": "c.jpg"}]


def test_parse_observations_handles_fences_and_bad_values():
    reply = "```json\n" + json.dumps([
        {"t": 0, "ingredient": "doodh (milk)", "action": "pouring milk", "flame": "MEDIUM", "hand_quantity_hint": "cup full", "confidence": "0.9"},
        {"t": 2.1, "ingredient": None, "action": "stirring", "flame": "huge", "hand_quantity_hint": "3 spoons"},
    ]) + "\n```"
    obs = parse_observations(reply, FRAMES)
    assert len(obs) == 3
    assert obs[0].hand_quantity_hint == "cup_full" and obs[0].flame == "medium" and obs[0].key == "a.jpg"
    assert obs[1].t == 2.0 and obs[1].hand_quantity_hint == "none" and obs[1].flame == "unknown"
    assert obs[2].confidence == 0.0  # missing frame gets a placeholder


def test_parse_observations_garbage():
    obs = parse_observations("sorry, I can't", FRAMES)
    assert len(obs) == 3 and all(o.confidence == 0 for o in obs)


def test_build_messages_labels_every_frame():
    msgs = build_messages(FRAMES, [b"x", b"y", b"z"])
    content = msgs[0]["content"]
    assert sum(1 for c in content if "image" in c) == 3
    assert any("t=2.0" in c.get("text", "") for c in content)


def test_agent_session_tools():
    s = AgentSession(chai_segments(), chai_frames(), 80.0)
    assert "दो कप पानी" in s.get_transcript(0, 10)
    assert "cup_full" in s.get_frames(0, 10)
    assert "अदरक" in s.find_said("थोड़ा सा अदरक")
    out = json.loads(s.normalise_quantity("थोड़ा सा", "ghee"))
    assert out["rule_id"] == "R-SMALL-FAT"
    s.flag_uncertain(2, "blurry", 14)
    assert s.flags[1][0]["reason"] == "blurry"
    assert len(s.trace) == 5
    prompt = build_prompt(s)
    assert "=== SAID" in prompt and "=== SAW" in prompt


def test_strands_tools_build():
    from andaaz.agent import make_tools

    tools = make_tools(AgentSession(chai_segments(), chai_frames(), 80.0))
    names = {t.tool_name for t in tools}
    assert names == {"get_transcript", "get_frames", "find_said", "normalise_quantity", "flag_uncertain"}
