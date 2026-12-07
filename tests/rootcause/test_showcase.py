import json

import pytest

from src.rootcause import showcase
from src.rootcause.evaluate import EVAL_SET_PATH


def _entry(i, fam, trap=False, cross=False):
    return {"event_id": f"E{i:03d}", "true_family": fam, "true_cause": f"c{i}", "is_trap": trap,
            "trap_kind": "x" if trap else None, "cross_family": cross, "meter": "M", "anchor_ts": "2026-11-26T10:00:00Z",
            "predicted_label": "device_fault", "episode_key": f"M@{i}"}


def _check(picked, k=6):
    assert len(picked) == k
    assert len({e["true_family"] for e in picked}) >= 4
    assert sum(e["is_trap"] for e in picked) >= 2
    assert sum(e["cross_family"] for e in picked) >= 1


def test_pick_showcase_coverage_synthetic():
    entries = ([_entry(i, f"F{i % 6 + 1}") for i in range(40)] + [_entry(50 + i, "F2", trap=True) for i in range(5)]
               + [_entry(60, "F5", trap=True, cross=True)])
    picked = showcase.pick_showcase(entries)
    _check(picked)
    assert picked == showcase.pick_showcase(list(reversed(entries)))  # deterministic, order-independent


@pytest.mark.skipif(not EVAL_SET_PATH.exists(), reason="eval set not built")
def test_pick_showcase_coverage():
    entries = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))["entries"]
    _check(showcase.pick_showcase(entries))


def test_cap_enforced(capsys):
    with pytest.raises(SystemExit) as ei:
        showcase.main(["--limit", "7"])
    assert ei.value.code == 2
    assert "Showcase is capped at 6 LLM runs; pass --allow-more to exceed it." in capsys.readouterr().err


def test_requires_key(monkeypatch, capsys):
    monkeypatch.delenv("AGENTROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(SystemExit) as ei:
        showcase.main([])
    assert ei.value.code == 3 and "AGENTROUTER_API_KEY" in capsys.readouterr().err
