"""The eval set is well-formed, and the scorer agrees with a perfect answer."""

import importlib.util
import json
from pathlib import Path

from tests.fakes import SNEHA

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eval_extraction", ROOT / "scripts" / "eval_extraction.py")


def load():
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_expected_has_a_sample_and_valid_fields():
    ev = load()
    cases = [c for c in ev.find_cases("") if not c[0].startswith("private/")]
    assert len(cases) >= 12
    for name, _path, exp in cases:
        assert set(ev.FIELDS) <= set(exp), name
        assert exp["language"] in ("te", "hi", "en"), name


def test_scorer_accepts_a_perfect_answer_and_catches_inventions():
    ev = load()
    exp = json.loads((ROOT / "eval/expected/te_sneha_blouse.json").read_text(encoding="utf-8"))
    draft = json.loads(json.dumps(SNEHA))
    draft["measurements"] += [
        {"item_index": 0, "name": "shoulder", "value": 14, "unit": "in", "source": "భుజం 14"},
        {"item_index": 0, "name": "sleeve length", "value": 11, "unit": "in", "source": "చేతులు 11"},
    ]
    assert all(ev.score(draft, exp).values())
    draft["trial_date"] = {"value": "2026-12-20", "source": "invented"}
    assert ev.score(draft, exp)["trial_date"] is False
