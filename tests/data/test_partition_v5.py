from src.data.partition_v5 import select_held_out_segments
from src.data_gen.v5.topology import build_topology, registry_frame


def _reg():
    return registry_frame(build_topology(42))


def test_whole_segments_held_out():
    reg = _reg()
    held = set(select_held_out_segments(reg))
    for seg, g in reg.groupby("segment_id"):
        ids = set(g["meter_id"])
        assert ids <= held or not (ids & held), seg


def test_both_substations_represented():
    reg = _reg()
    held = select_held_out_segments(reg)
    assert set(reg.set_index("meter_id").loc[held, "substation_id"]) == {"S1", "S2"}


def test_fraction_between_18_and_22_percent():
    reg = _reg()
    assert 0.18 <= len(select_held_out_segments(reg)) / len(reg) <= 0.22


def test_deterministic():
    assert select_held_out_segments(_reg()) == select_held_out_segments(_reg())
