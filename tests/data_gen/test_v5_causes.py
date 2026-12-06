from collections import Counter

from src.data_gen.v5.causes import CAUSES, FAMILY_LABELS, LABEL_FAMILY, candidates


def test_28_causes_six_families():
    assert len(CAUSES) == 28
    assert {c.family for c in CAUSES.values()} == set(FAMILY_LABELS)
    assert len(candidates("F5")) == 4
    assert all(4 <= len(candidates(f)) <= 5 for f in FAMILY_LABELS)
    assert LABEL_FAMILY["constant_bias"] == "F2" and len(LABEL_FAMILY) == 9


def test_no_single_giveaway_clue():
    for c in CAUSES.values():
        assert len(c.clues) >= 2, c.id
    tag_users = Counter(tag for c in CAUSES.values() for tag in set(c.clues))
    assert all(n >= 2 for n in tag_users.values()), [t for t, n in tag_users.items() if n < 2]


def test_descriptions_do_not_name_other_causes():
    for c in CAUSES.values():
        for other in CAUSES:
            assert other not in c.description
