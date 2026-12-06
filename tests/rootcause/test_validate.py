from src.rootcause.validate import check_verdict, ungrounded_numbers


def test_ungrounded_numbers():
    outs = ['{"v_max": 262.4, "error_minutes": 14}']
    assert ungrounded_numbers("Peak 262.4 V for 14 min on MS212-TN-0005 at 2026-11-26T10:00", outs) == []
    assert ungrounded_numbers("Peak 270 V", outs) == ["270"]
    assert ungrounded_numbers("262.40 V", outs) == []


def test_check_verdict_flags_each_problem():
    cands = ["a", "b", "family_looks_wrong"]
    good = {"cause": "a", "runner_up": "b", "confidence": 0.6, "suggested_family": None,
            "evidence": [{"tool": "x", "fact": "14 errors"}], "discarded": [], "explanation": "ok"}
    assert check_verdict(good, cands, ['{"n": 14}']) == []
    assert any("not one of the candidates" in p for p in check_verdict({**good, "cause": "zzz"}, cands, []))
    assert any("suggested_family" in p for p in check_verdict({**good, "cause": "family_looks_wrong"}, cands, ['14']))
    assert any("confidence" in p for p in check_verdict({**good, "confidence": 3}, cands, ['14']))
    assert any("missing key" in p for p in check_verdict({"cause": "a"}, cands, []))
