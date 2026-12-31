import dataclasses

import numpy as np
import pytest

from blockwise import corridor as C
from blockwise.instance import Instance, generate, validate
from blockwise.traffic import PLAN_DAYS, sample_lateness


def test_national_data_is_complete():
    st, tr, stops = C.national()
    assert len(st) > 7000 and len(stops) > 5000
    assert st.lon.between(68, 98).all() and st.lat.between(6, 37.5).all()
    for codes, arr, dep in list(stops.values())[::50]:
        assert (arr <= dep).all() and (arr[1:] >= dep[:-1]).all() and set(codes) <= set(st.index)


def test_known_train_matches_source():
    """12615 Grand Trunk Express leaves Ballarshah 08:55 and passes Sevagram at 10:59 in the public timetable."""
    gt = next(p for p in C.get("SEGM-BPQ").paths if p.train == "12615")
    assert gt.line == "UP" and gt.dep[0] == 8 * 60 + 55 and gt.arr[-1] == 10 * 60 + 59 and len(gt.days) == 7


@pytest.mark.parametrize("cid", ["SEGM-BPQ", "NDLS-MTJ", "GHY-NBQ", "TVC-ERS", "HWH-BWN"])
def test_corridors_across_india(cid):
    net = C.get(cid)
    assert (net.section_km >= C.MIN_SECTION - .1).all() and net.section_km.max() < 60
    assert len(net.power_zone) == net.n and {d for d, _, _ in net.crews.values()} == {"ENG", "TRD", "SNT"}
    covered = {s for d, lo, hi in net.crews.values() if d == "TRD" for s in range(lo, hi + 1)}
    assert covered == set(range(net.n))
    for p in net.paths:
        assert p.days and 0 <= p.first and p.first + len(p.arr) - 1 <= net.n
        assert all(a <= d for a, d in zip(p.arr, p.dep)) and all(d <= a for d, a in zip(p.dep, p.arr[1:])), p.train


def test_every_catalogue_corridor_builds():
    cat = C.catalogue()
    assert len(cat) >= 40 and cat.zone.nunique() >= 15
    for cid in cat.id:
        assert C.get(cid).n >= 5


def test_trains_may_join_and_leave():
    net = C.get("NDLS-MTJ")
    assert any(p.first > 0 for p in net.paths) and any(len(p.arr) - 1 < net.n - p.first for p in net.paths)


@pytest.mark.parametrize("cid,msg", [("SEGM", "two station codes"), ("SEGM-XXXX", "Unknown station"), ("SEGM-SEGM", "different"),
                                     ("SEGM-GHY", "No timetabled train"), ("NDLS-MAS", "Split it")])
def test_bad_routes_are_explained(cid, msg):
    with pytest.raises(C.RouteError, match=msg):
        C.get(cid)


def test_planner_and_test_lateness_come_from_different_days():
    from blockwise.simulate import TEST_DAYS
    assert PLAN_DAYS[1] <= TEST_DAYS[0]
    q = C.zone_lateness("CR")
    assert len(q) == 30 and q.date.is_monotonic_increasing


def test_simulated_lateness_matches_observation():
    net = C.get("SEGM-BPQ")
    rng = np.random.default_rng(0)
    trains = 7 * sum(len(p.days) for p in net.paths) / 7 + sum(6 in p.days for p in net.paths)
    mean = np.mean([sum(sample_lateness(rng, net, 7).values()) / trains for _ in range(30)])
    seen = net.late_scale * C.zone_lateness("CR")["mean"].iloc[:15].mean()
    assert .6 * seen < mean < 1.15 * seen          # capped at 12 hours, so slightly below


def test_generation_is_reproducible_and_seed_dependent():
    assert generate(5).to_json() == generate(5).to_json() != generate(6).to_json()


@pytest.mark.parametrize("seed", range(8))
def test_instances_valid_and_in_scope(seed):
    inst = generate(seed)
    assert 60 <= len(inst.jobs) <= 105 and inst.simulated
    assert Instance.from_json(inst.to_json()) == inst


@pytest.mark.parametrize("change,msg", [
    ({"line": "MIDDLE"}, "unknown line"), ({"duration": 300}, "duration"), ({"section": 40}, "section"),
    ({"crew": "ENG-9"}, "crew"), ({"deadline": 0}, "release"), ({"priority": 9}, "priority"),
])
def test_validation_rejects_bad_jobs(change, msg):
    inst = generate(1)
    inst.jobs[0] = dataclasses.replace(inst.jobs[0], **change)
    with pytest.raises(ValueError, match=msg):
        validate(inst)


def test_travel_time_is_symmetric_and_grows():
    net = C.get()
    assert net.travel_min(0, 9) == net.travel_min(9, 0) > net.travel_min(0, 4) > net.travel_min(2, 2)
