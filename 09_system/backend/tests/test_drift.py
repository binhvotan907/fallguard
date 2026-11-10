"""PSI: dữ liệu cùng phân bố với tham chiếu → ổn định; dữ liệu lệch → drift."""
import random

from app.services import drift


def make_ref(rng):
    feats = ["pose_obs_ratio", "a", "b"]
    edges = [round(-1.28 + i * 0.32, 2) for i in range(9)]   # ~ phân vị 10..90% của N(0,1)
    vals = [rng.gauss(0, 1) for _ in range(20000)]
    probs, _ = drift._hist(vals, edges)
    bins = {f: {"edges": edges, "probs": probs, "nan_rate": 0.0, "mean": 0.0} for f in feats[1:]}
    bins["pose_obs_ratio"] = {"edges": [0.5], "probs": [0.0, 1.0], "nan_rate": 0.0, "mean": 1.0}
    return {"features": feats, "bins": bins}


def test_psi_stable_vs_shift():
    rng = random.Random(0)
    ref = make_ref(rng)
    same = [[1.0, rng.gauss(0, 1), rng.gauss(0, 1)] for _ in range(1000)]
    shifted = [[1.0, rng.gauss(1.2, 1), rng.gauss(0, 2)] for _ in range(1000)]
    r1, r2 = drift.compute(ref, same), drift.compute(ref, shifted)
    assert r1["n"] == 1000 and r1["max_psi"] < 0.05
    assert r2["max_psi"] > 0.25
    assert drift.status_of(r1) == "stable"
    assert drift.status_of({**r2, "median_psi": 0.4}) == "drift"
    assert drift.status_of({**r1, "median_psi": 0.15}) == "watch"


def test_filter_no_person_and_insufficient():
    rng = random.Random(1)
    ref = make_ref(rng)
    rows = [[0.0, 5.0, 5.0]] * 500 + [[1.0, rng.gauss(0, 1), None] for _ in range(100)]
    r = drift.compute(ref, rows)
    assert r["n"] == 100                                  # bỏ mẫu không có người
    assert drift.status_of(r) == "insufficient"           # < drift_min_samples
    b = next(x for x in r["features"] if x["name"] == "b")
    assert b["cur_nan"] == 1.0 and b["nan_psi"] > 1        # mất hết giá trị → PSI tỉ lệ thiếu rất cao


def test_endpoint_without_reference(client, admin):
    r = client.get("/api/monitoring/drift", headers=admin).json()
    assert "available" in r
