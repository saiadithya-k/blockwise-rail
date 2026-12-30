"""Tiny cases with known answers, plus brute-force proof that CP-SAT finds the true optimum."""
from itertools import product

import numpy as np
import pytest

from blockwise import corridor as C
from blockwise.checker import check
from blockwise.config import DAY, PlannerConfig
from blockwise.instance import generate
from blockwise.optimise import Beliefs, Context, _Problem, _solve, columns, normal, optimise, postpone_cost, robust


def test_compatible_jobs_share_one_block(tiny, job):
    inst = tiny(job("A", "WELD_REPAIR"), job("B", "OHE_INSPECTION", crew="TRD-1", machine="TOWER_WAGON-1"))
    for f in (normal, robust):
        p = f(inst)
        assert len(p.blocks) == 1 and sorted(p.blocks[0].jobs) == ["A", "B"]
        assert p.blocks[0].power_off and check(inst, p) == []


def test_sharing_can_be_switched_off(tiny, job):
    inst = tiny(job("A", "WELD_REPAIR"), job("B", "OHE_INSPECTION", crew="TRD-1", machine="TOWER_WAGON-1"))
    assert len(robust(inst, sharing=False).blocks) == 2


def test_incompatible_jobs_never_share(tiny, job):
    inst = tiny(job("A", "RAIL_RENEWAL", machine="RAIL_CRANE-1"),
                job("B", "OHE_INSPECTION", crew="TRD-1", machine="TOWER_WAGON-1"))
    p = normal(inst)
    assert len(p.blocks) == 2 and check(inst, p) == []


def test_same_crew_far_apart_gets_travel_time(tiny, job):
    # both critical and due within a 6-hour window, so they must be close in time
    a = job("A", section=0, critical=True, deadline=6 * 60, crew="ENG-1")
    b = job("B", section=3, critical=True, deadline=6 * 60, crew="ENG-1")
    p = normal(tiny(a, b))
    x, y = sorted(p.blocks, key=lambda b: b.start)
    assert y.start - x.end >= C.travel_min(0, 3) and check(tiny(a, b), p) == []


def test_impossible_deadline_is_reported_not_hidden(tiny, job):
    inst = tiny(job("A", critical=True, deadline=30), job("B", section=5, crew="ENG-2"))
    for f in (normal, robust):
        p = f(inst)
        assert p.status == "NO_VALID_PLAN" and p.solver["missed_critical"] == ["A"]
        assert "infeasible" in p.solver["invalid_reason"]
        assert "B" in p.starts()          # the rest is still planned
        assert check(inst, p) == []       # and the checker accepts it only because it is declared invalid
        p.status = "OPTIMAL"
        assert {v.rule for v in check(inst, p)} == {"S7"}


def test_worthless_slot_is_declined_with_reason(tiny, job):
    inst = tiny(job("A", priority=4, defects=0, days_since=10, asset_age=2.0))
    p = robust(inst, weights=PlannerConfig().weights.__class__(block_min=50.0))
    assert p.blocks == [] and "postponing costs" in p.unscheduled["A"]


@pytest.mark.parametrize("mode", ["normal", "robust"])
@pytest.mark.parametrize("seed", range(4))
def test_matches_brute_force(tiny, job, mode, seed):
    """Enumerate every combination of generated columns for four jobs that fight over one crew and one line."""
    rng = np.random.default_rng(seed)
    jobs = [job("A", section=1, minutes=int(rng.integers(50, 170)), deadline=2 * DAY, critical=True),
            job("B", section=2, minutes=int(rng.integers(50, 170))),
            job("C", "TURNOUT_REPAIR", section=1, minutes=int(rng.integers(50, 170))),
            job("D", "OHE_INSPECTION", section=1, crew="TRD-1", machine="TOWER_WAGON-1")]
    inst = tiny(*jobs)
    cfg = PlannerConfig(mode=mode, slots_per_day=1, levels=(.8,), time_limit=20)
    bel = Beliefs(inst, cfg)
    post = postpone_cost(inst, bel, cfg)
    cols = columns(inst, bel, cfg, Context(), post)
    prob = _Problem(inst, cols, post, cfg, Context(), False)
    by_first = {j.id: [None] + [i for i, c in enumerate(cols) if c.jobs[0].id == j.id] for j in jobs}
    best = np.inf
    for combo in product(*by_first.values()):
        sol = [i for i in combo if i is not None]
        ids = [j.id for i in sol for j in cols[i].jobs]
        if len(ids) != len(set(ids)) or any(prob.clash(a, b) for k, a in enumerate(sol) for b in sol[k + 1:]):
            continue
        load = {}
        for i in sol:
            for j in cols[i].jobs:
                key = j.crew, cols[i].start // DAY
                load[key] = load.get(key, 0) + cols[i].booked
        obj = prob.objective(set(sol))
        if max(load.values(), default=0) <= 480 and obj is not None:
            best = min(best, obj)
    r = _solve(inst, cols, post, cfg, Context(), False, 20)
    assert r.status == "OPTIMAL"
    assert r.objective == pytest.approx(best, rel=0.0021)
    assert r.bound <= best + 1


@pytest.mark.parametrize("seed", [31, 32, 33])
def test_full_plans_pass_the_checker(seed):
    inst = generate(seed, n_jobs=45)
    for f in (normal, robust):
        p = f(inst, time_limit=8)
        assert check(inst, p) == []
        assert all(b.end - b.start <= 240 for b in p.blocks)


def test_adding_a_job_does_not_change_beliefs_about_others():
    a = generate(22, n_jobs=30)
    b = generate(22, n_jobs=30)
    b.jobs = b.jobs[:-1]
    cfg = PlannerConfig()
    assert np.allclose(Beliefs(a, cfg).dur[:, :-1], Beliefs(b, cfg).dur)


def test_robust_never_books_critical_work_below_p90(week):
    inst, _, p = week
    crit = {j.id for j in inst.jobs if j.critical}
    assert crit and all(b.level >= .9 for b in p.blocks if crit & set(b.jobs))


def test_optimise_is_deterministic_in_what_it_values(week):
    inst, _, p = week
    q = optimise(inst, PlannerConfig(time_limit=20), name="robust")
    assert q.solver["objective"] == pytest.approx(p.solver["objective"], rel=0.005)


def test_crew_guard_keeps_crews_free_after_the_booked_end():
    from blockwise.optimise import guarded
    inst = generate(21, n_jobs=30)
    p = guarded(inst, time_limit=20)
    assert check(inst, p) == []
    bel = Beliefs(inst, PlannerConfig(crew_guard=.9))
    use = {}
    for b in p.blocks:
        js = [inst.job(j) for j in b.jobs]
        long = max(b.end, b.start + bel.booked(bel.bundle_minutes(js), .9))
        for r in {r for j in js for r in (j.crew, j.machine) if r}:
            use.setdefault(r, []).append((b.start, long, b.section))
    for items in use.values():
        items.sort()
        for (_, e, s), (t, _, q) in zip(items, items[1:]):
            assert t >= e + C.travel_min(s, q)
