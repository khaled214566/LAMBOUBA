import pandas as pd

from src.data_gen.v5.topology import assets_frame, build_topology, customers_frame


def test_shape():
    topo = build_topology(seed=42)
    assert len(topo.meters) == 200
    assert set(topo.substations) == {"S1", "S2"}
    assert all(len(f) == 6 for f in topo.substations.values())
    assert topo.substations["S1"] == [f"feeder_{i:02d}" for i in range(1, 7)]
    assert topo.substations["S2"] == [f"feeder_{i:02d}" for i in range(7, 13)]


def test_segments_3_to_6_and_single_feeder():
    topo = build_topology(seed=42)
    assert sum(len(v) for v in topo.segments.values()) == 200
    for seg, ids in topo.segments.items():
        assert 3 <= len(ids) <= 6, seg
        assert len({topo.feeder_of(m) for m in ids}) == 1


def test_dcus_20_to_30_gprs_bypass_and_some_span_two_feeders():
    topo = build_topology(seed=42)
    by_id = {m.meter_id: m for m in topo.meters}
    assert all(20 <= len(ids) <= 30 for ids in topo.dcus.values())
    assert all(by_id[m].comm_channel != "Cellular-4G" for ids in topo.dcus.values() for m in ids)
    assert all(m.dcu_id is None for m in topo.meters if m.comm_channel == "Cellular-4G")
    assert all(m.dcu_id is not None for m in topo.meters if m.comm_channel != "Cellular-4G")
    assert any(len({by_id[m].feeder_id for m in ids}) == 2 for ids in topo.dcus.values())


def test_batches_span_feeders_and_age_mix():
    topo = build_topology(seed=42)
    df = assets_frame(topo)
    reg = pd.DataFrame({"meter_id": [m.meter_id for m in topo.meters],
                        "feeder_id": [m.feeder_id for m in topo.meters]})
    feeders_per_batch = df.merge(reg).groupby("batch_id")["feeder_id"].nunique()
    assert (feeders_per_batch >= 3).all()
    assert df.groupby("batch_id")["model"].nunique().max() == 1
    age = (pd.Timestamp("2026-11-13") - pd.to_datetime(df["install_date"])).dt.days / 365.25
    assert 0.18 <= (age >= 9).mean() <= 0.32
    assert 0.25 <= (df["location"] == "outdoor").mean() <= 0.45


def test_customers_frame():
    c = customers_frame(build_topology(seed=42))
    assert list(c.columns) == ["meter_id", "contract", "occupant_change_date", "prior_fraud_cases"]
    assert 0.02 <= (c["prior_fraud_cases"] >= 1).mean() <= 0.12


def test_deterministic():
    a, b = build_topology(seed=42), build_topology(seed=42)
    assert assets_frame(a).equals(assets_frame(b))
    assert a.segments == b.segments and a.dcus == b.dcus
