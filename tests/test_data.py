import dataclasses
import itertools

import pytest

from blockwise import corridor as C
from blockwise.instance import Instance, generate, validate


def test_real_timetable_is_complete_and_monotone():
    tt = C.timetable()
    assert len(tt) == 109 and len(C.stations()) == 12
    for p in tt:
        assert len(p.arr) == 12
        assert all(a <= d for a, d in zip(p.arr, p.dep))
        assert all(d < a for d, a in zip(p.dep, p.arr[1:])), p.train


def test_known_train_matches_source():
    gt = next(p for p in C.timetable() if p.train == "12615")   # Grand Trunk Express
    assert gt.line == "UP" and gt.dep[0] == 8 * 60 + 55 and gt.arr[-1] == 10 * 60 + 59


def test_generation_is_reproducible_and_seed_dependent():
    assert generate(5).to_json() == generate(5).to_json() != generate(6).to_json()


@pytest.mark.parametrize("seed", range(12))
def test_instances_valid_and_in_scope(seed):
    inst = generate(seed)
    assert 60 <= len(inst.jobs) <= 100 and inst.simulated
    assert {j.dept for j in inst.jobs} == {"ENG", "TRD", "SNT"}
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
    for a, b in itertools.combinations(range(C.N_SEC), 2):
        assert C.travel_min(a, b) == C.travel_min(b, a) > C.travel_min(a, a)
    assert C.travel_min(0, 10) > C.travel_min(0, 5)
