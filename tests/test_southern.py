import json

import numpy as np
import pandas as pd

from blockwise import corridor as C
from blockwise import southern as S
from blockwise.config import RESULTS
from blockwise.reliability import saved_calibration


def test_corridors_build_and_do_not_overlap():
    pairs = []
    for cid in S.IDS:
        net = C.get(cid)
        assert net.zone == "SR" and net.n >= 5 and net.km[-1] <= C.LONGEST_TESTED
        pairs += [frozenset(p) for p in zip(net.codes, net.codes[1:])]
    assert len(S.IDS) == 24 and len(set(pairs)) == len(pairs)


def test_notices_are_complete_and_sourced():
    n = S.notices()
    assert n.id.is_unique and n.source.str.startswith("https://").all()
    assert n.length.between(120, 11 * 60).all() and set(n.kind) == {"maintenance", "construction"}
    for r in n.itertuples():
        assert r.sections and max(r.sections) < C.get(r.corridor).n
        assert all(pd.Timestamp(d).year in (2025, 2026) for d in r.dates)
    assert n.set_index("id").length[7] == 210              # 22:00 to 01:30 crosses midnight


def test_yard_falls_into_the_right_section():
    net = C.get("CGL-VM")
    assert [net.codes[s] for s in S._touch("CGL-VM", "PEI", "PEI")] == ["PEI"]
    assert S._touch("CGL-VM", "TMV", "MTL") == (net.codes.index("TMV"),)


def test_rank_is_low_for_a_quiet_hour_and_high_for_a_busy_one(monkeypatch):
    real = S.notices()
    one = real[real.id == 9].copy()
    curves: dict = {}
    S.rank_notices(curves)
    curve = np.array(curves[9])
    out = []
    for k in (int(curve.argmin()), int(curve.argmax())):
        one["t0"] = k * S.STEP
        monkeypatch.setattr(S, "notices", lambda: one)
        out.append(float(S.rank_notices()["rank"].iloc[0]))
    assert out[0] < 5 and out[1] > 95


def test_settings_are_the_frozen_national_ones():
    d = pd.read_csv(RESULTS / "national.csv.gz")
    cost = d.groupby(["method", "dial", "corridor"]).total_cost.mean().groupby(["method", "dial"]).mean()
    for m, dial in S.FROZEN.items():
        assert cost[m].idxmin() == dial
    assert saved_calibration(.15).dial == .97


def test_server_offers_every_saved_corridor_and_nothing_else():
    from fastapi.testclient import TestClient

    from blockwise.api import app
    c = TestClient(app)
    for cid in S.IDS:
        r = c.get(f"/corridors/{cid}.json")
        assert r.status_code == 200 and r.json()["net"]["id"] == cid
    assert c.get("/corridors/XX-YY.json").status_code == 404


def test_repair_works_on_a_machine_that_never_saw_the_plan():
    from fastapi.testclient import TestClient

    from blockwise import api
    c = TestClient(api.app)
    p = c.post("/api/plan", json={"corridor": "ERS-KTYM", "seed": 3, "time_limit": 5}).json()
    keep = ("id", "section", "line", "start", "end", "jobs", "power_off", "disconnect")
    sent = {"corridor": "ERS-KTYM", "seed": 3, "unscheduled": p["unscheduled"],
            "blocks": [{k: b[k] for k in keep} for b in p["blocks"]]}
    ask = {"plan_id": p["plan_id"], "resource": "ENG-1", "day": 1, "hours": 48}
    here = c.post("/api/replan", json=ask).json()
    api.PLANS.clear()
    assert c.post("/api/replan", json=ask).status_code == 404
    there = c.post("/api/replan", json={**ask, "plan": sent}).json()
    assert there["diff"] == here["diff"] and there["violations"] == []
    sent["blocks"][1] = {**sent["blocks"][0], "id": "X", "jobs": sent["blocks"][1]["jobs"]}
    api.PLANS.clear()
    assert c.post("/api/replan", json={**ask, "plan": sent}).status_code == 422
    sent["blocks"][1]["jobs"] = ["NOPE"]
    assert c.post("/api/replan", json={**ask, "plan": sent}).status_code == 422


def test_models_work_on_a_read_only_disk(monkeypatch):
    from blockwise import models

    def refuse(*a):
        raise OSError("read-only")
    monkeypatch.setattr(models, "_save", refuse)
    monkeypatch.setattr(models, "MODELS", models.MODELS / "missing")
    models._bundle.cache_clear()
    try:
        assert models.info()["simulated"] and len(models.load()) == 2
    finally:
        models._bundle.cache_clear()


def test_only_the_public_page_may_call_from_another_site():
    from fastapi.testclient import TestClient

    from blockwise.api import app
    c, ask = TestClient(app), {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    ok = c.options("/api/plan", headers={"Origin": "https://blockwise-rail.vercel.app", **ask})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "https://blockwise-rail.vercel.app"
    assert "access-control-allow-origin" not in c.get("/api/health", headers={"Origin": "https://example.com"}).headers


def test_saved_study_is_whole_and_safe():
    d = pd.read_csv(RESULTS / "southern.csv")
    assert len(d) == 24 * 3 * 6 and d.violations.sum() == 0
    a, b = S.summary(d)
    pd.testing.assert_frame_equal(b, pd.read_csv(RESULTS / "southern_tests.csv"), check_dtype=False)
    assert set(json.loads((RESULTS / "southern_curves.json").read_text())) == {str(i) for i in range(1, 19)}


def test_public_check_refuses_oversized_plans():
    from fastapi.testclient import TestClient

    from blockwise.api import app
    base = {"planner": "robust", "seed": 1, "status": "FEASIBLE", "unscheduled": {}, "corridor": "ERS-KTYM"}
    client = TestClient(app)
    assert client.post("/api/check", json={**base, "blocks": [{}] * 301}).status_code == 422
    assert client.post("/api/check", json={**base, "blocks": [], "seed": 10**12}).status_code == 422
    assert client.post("/api/check", json={**base, "blocks": []}).status_code == 200
