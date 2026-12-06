import pandas as pd
import pytest

from src.data_gen.v5.generate import generate_v5
from src.rootcause.store import V5Store


@pytest.fixture(scope="session")
def v5_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("v5_small")
    generate_v5(root, seed=11, n_meters=48, n_days=3)
    return root


@pytest.fixture(scope="session")
def store(v5_root):
    return V5Store(v5_root)


@pytest.fixture(scope="session")
def answer_key(v5_root):
    # Tests may read the answer key directly; the tool layer may not.
    return pd.read_parquet(v5_root / "answer_key" / "root_causes.parquet")


@pytest.fixture(scope="session")
def any_meter(store):
    return store.meter_ids[0]


@pytest.fixture(scope="session")
def sample_anchors(store):
    meters = store.meter_ids
    times = pd.date_range("2026-11-13T06:00Z", "2026-11-15T22:00Z", periods=20)
    return [(meters[(i * 7) % len(meters)], t) for i, t in enumerate(times)]
