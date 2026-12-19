import json
import os

from andaaz.schema import FrameObservation, RecipeDraft
from andaaz.transcript import parse_transcribe_json

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def chai_segments():
    with open(os.path.join(FIX, "transcribe_chai.json"), encoding="utf-8") as fh:
        return parse_transcribe_json(json.load(fh))


def chai_frames():
    with open(os.path.join(FIX, "vision_chai.json"), encoding="utf-8") as fh:
        return [FrameObservation(**o) for o in json.load(fh)]


def chai_draft(**overrides) -> RecipeDraft:
    data = {
        "title": "Adrak wali chai",
        "summary": "Ghar wali adrak chai, doodh aur chai patti ke saath",
        "servings_phrase": None,
        "steps": [
            {"title": "Paani daalo", "instruction": "Pan mein paani daal ke gas on karo.", "cue": None,
             "start_t": 4, "end_t": 10, "evidence_frame_t": 6, "flame": "medium",
             "additions": [{"ingredient": "Paani (water)", "phrase_heard": "दो कप पानी", "visual_hint": "cup_full", "hint_frame_t": 6}]},
            {"title": "Adrak ghiso", "instruction": "Adrak ko seedha pan mein kaddukas karo.", "cue": "Adrak ki khushboo aane lage",
             "start_t": 11, "end_t": 20, "evidence_frame_t": 14,
             "additions": [{"ingredient": "Adrak (ginger)", "phrase_heard": "थोड़ा सा अदरक", "visual_hint": "grated_small", "hint_frame_t": 14}]},
            {"title": "Chai patti daalo", "instruction": "Ubalte paani mein chai patti daalo.", "cue": "Paani ka rang bhura ho jaaye",
             "start_t": 33, "end_t": 40, "evidence_frame_t": 36,
             "additions": [{"ingredient": "Chai patti (tea leaves)", "phrase_heard": "दो चम्मच", "visual_hint": None}]},
            {"title": "Cheeni daalo", "instruction": "Cheeni daal ke chalao.", "cue": "Cheeni ghul jaaye",
             "start_t": 45, "end_t": 52, "evidence_frame_t": 48,
             "additions": [{"ingredient": "Cheeni (sugar)", "phrase_heard": "थोड़ी सी चीनी", "visual_hint": "spoon_heaped", "hint_frame_t": 48}]},
            {"title": "Doodh daalo", "instruction": "Doodh daalo aur ubaal aane do, phir gas band.", "cue": "Rang gehra bhura ho jaaye aur ubaal upar aaye",
             "start_t": 57, "end_t": 78, "evidence_frame_t": 72,
             "additions": [{"ingredient": "Doodh (milk)", "phrase_heard": "एक कप दूध", "visual_hint": "cup_full", "hint_frame_t": 60}]},
        ],
    }
    data.update(overrides)
    return RecipeDraft.model_validate(data)
