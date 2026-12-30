import copy

import pytest

from blockwise.checker import check
from blockwise.config import DAY, PlannerConfig
from blockwise.horizon import plan_weeks
from blockwise.instance import generate
from blockwise.optimise import optimise
from blockwise.replan import (
    FREEZE,
    Disruption,
    apply_event,
    diff,
    keep_going,
    random_disruption,
    repair_greedy,
    replan,
)

CFG = PlannerConfig(time_limit=10)


@pytest.mark.parametrize("k", range(4))
def test_repaired_plans_are_valid_and_respect_the_event(week, k):
    inst, _, plan = week
    d = random_disruption(inst, plan, k)
    new = apply_event(inst, plan, d)[0]
    for q in (replan(inst, plan, d, cfg=CFG), repair_greedy(inst, plan, d), keep_going(inst, plan, d)):
        assert check(new, q) == []
        for b in q.blocks:
            for j in b.jobs:
                for r in (new.job(j).crew, new.job(j).machine):
                    if b.start >= d.now:
                        assert not any(b.start < y and x < b.end for x, y in d.unavailable.get(r, ()))


def test_nothing_happens_when_nothing_changed(week):
    inst, _, plan = week
    q = replan(inst, plan, Disruption(2 * DAY, "none", "nothing"), cfg=CFG)
    assert diff(plan, q)["changes"] == 0


def test_started_blocks_stay_frozen(week):
    inst, _, plan = week
    d = random_disruption(inst, plan, 1)
    q = replan(inst, plan, d, cfg=CFG)
    now = {tuple(b.jobs): b.start for b in q.blocks}
    for b in plan.blocks:
        if b.start < d.now:
            assert now[tuple(b.jobs)] == b.start
        elif b.start < d.now + FREEZE:
            assert now.get(tuple(b.jobs), b.start) >= d.now


def test_minimal_change_beats_free_reoptimisation(week):
    inst, _, plan = week
    total = [0, 0]
    for k in range(4):
        d = random_disruption(inst, plan, k)
        total[0] += diff(plan, replan(inst, plan, d, True, CFG))["changes"]
        total[1] += diff(plan, replan(inst, plan, d, False, CFG))["changes"]
    assert total[0] <= total[1]


def test_urgent_job_is_added(week, job):
    inst, _, plan = week
    j = job("URGENT1", section=4, crew="ENG-2", critical=True, release=2 * DAY, deadline=3 * DAY + 360, priority=1)
    q = replan(inst, plan, Disruption(2 * DAY, "urgent_job", "x", new_job=j), cfg=CFG)
    assert q.block_of("URGENT1").end <= j.deadline


def test_diff_counts():
    inst = generate(24, n_jobs=12)
    p = optimise(inst, CFG)
    q = copy.deepcopy(p)
    q.blocks[0].start += 60
    lost = q.blocks.pop()
    assert diff(p, q)["changes"] == len(q.blocks[0].jobs) + len(lost.jobs)


def test_four_week_plan():
    inst = generate(8, n_jobs=60, days=28)
    out = plan_weeks(inst, PlannerConfig(time_limit=6))
    assert len(out["weeks"]) == 4
    seen = [j for _, p in out["weeks"] for j in p.starts()]
    assert len(seen) == len(set(seen))
    for sub, p in out["weeks"]:
        assert check(sub, p) == []
    placed = {j: w for w, (_, p) in enumerate(out["weeks"]) for j in p.starts()}
    for j in inst.jobs:
        if j.critical:
            assert placed[j.id] <= out["assignment"][j.id]
    assert len(seen) + len(out["never"]) == len(inst.jobs)
