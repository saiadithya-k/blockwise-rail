import numpy as np
import pytest

from blockwise import world
from blockwise.baselines import fcfs, greedy
from blockwise.checker import check
from blockwise.instance import generate
from blockwise.plan import Block, Plan
from blockwise.simulate import execute_blocks, make_scenarios, simulate
from blockwise.traffic import Closures, Train, dispatch, nominal_trains


def train(ready, run=10.0, weight=1.0, electric=True, tid="T"):
    return Train(tid, tid, "FREIGHT", "DN", electric, weight, ready, None, (run,) * 11)


def test_free_train_runs_without_delay():
    e, x = dispatch([train(100)])
    assert e[0, 0] == 100 and x[0, -1] == 210


def test_train_waits_exactly_until_block_ends():
    # would enter section 0 at 100, block is 90-150: leaves at 150
    e, _ = dispatch([train(100)], Closures.from_blocks([("DN", 0, 90, 150, False, False)]))
    assert e[0, 0] == 150


def test_train_must_clear_before_block_starts():
    e, _ = dispatch([train(100)], Closures.from_blocks([("DN", 0, 105, 150, False, False)]))
    assert e[0, 0] == 150


def test_other_line_is_not_blocked():
    e, _ = dispatch([train(100)], Closures.from_blocks([("UP", 0, 90, 150, False, False)]))
    assert e[0, 0] == 100


def test_power_off_stops_electric_but_not_diesel_in_the_neighbour_section():
    cl = Closures.from_blocks([("DN", 1, 100, 200, True, False)])       # zone 0 covers sections 0 and 1
    e, _ = dispatch([train(110, electric=True), train(150, electric=False, tid="D")], cl)
    assert e[0, 0] == 200 and e[1, 0] == 150
    assert e[1, 1] == 200                                                # the blocked section itself stops everyone


def test_queue_leaves_one_by_one_and_important_train_first():
    cl = Closures.from_blocks([("DN", 0, 90, 150, False, False)])
    e, _ = dispatch([train(100, weight=.6), train(110, weight=3.0, tid="VIP")], cl)
    assert e[1, 0] == 150 and e[0, 0] == 162                             # 10 min run + 2 min clearing


def test_signal_disconnection_slows_the_other_line():
    cl = Closures.from_blocks([("UP", 0, 90, 150, False, True)])
    _, x = dispatch([train(100)], cl)
    assert x[0, 0] == 113


def _plan(*blocks):
    return Plan("t", 1, "HEURISTIC", list(blocks), {})


def test_overrun_pushes_then_cancels_the_next_job_of_the_same_crew(tiny, job):
    inst = tiny(job("A", section=1), job("B", section=2))
    a = Block("B1", 1, "DN", 1000, 1060, ["A"], False, False)
    b = Block("B2", 2, "DN", 1110, 1170, ["B"], False, False)
    ok = execute_blocks(_plan(a, b), inst, {"A": 1.0, "B": 1.0})
    assert ok.done == {"A": 1060, "B": 1170}
    late = execute_blocks(_plan(a, b), inst, {"A": 1.3, "B": 1.0})
    assert late.actual["B2"][0] > 1110 and not late.cancelled
    lost = execute_blocks(_plan(a, b), inst, {"A": 2.0, "B": 1.0})
    assert lost.cancelled == ["B2"] and "B" not in lost.done


def test_no_blocks_means_no_delay():
    inst = generate(3)
    for sc in make_scenarios(inst, 2):
        m = simulate(_plan(), inst, sc).metrics
        assert m["delay_min"] == 0 and m["jobs_done_pct"] == 0


def test_scenarios_are_reproducible():
    inst = generate(3)
    a, b = make_scenarios(inst, 2), make_scenarios(inst, 2)
    assert a[1].ratio == b[1].ratio and np.array_equal(a[1].base[1], b[1].base[1])


@pytest.mark.parametrize("seed", range(6))
def test_baselines_obey_every_rule(seed):
    inst = generate(seed)
    for f in (fcfs, greedy):
        assert check(inst, f(inst)) == []


def test_total_overrun_is_in_the_reported_range():
    """Assumption A14: between 5 and 23 % of booked time. This corridor had about 23 % (UCLA 2026)."""
    from blockwise.history import duration_history
    r = duration_history(20000, seed=5)
    over = (np.maximum(r.ratio - 1, 0) * r.requested).sum() / r.requested.sum()
    assert .05 < over < .23


def test_hidden_world_is_probabilistic():
    p = world.failure_prob(generate(1).jobs[0].features)
    assert 0 < p < 1


def test_analytic_delay_estimate_tracks_simulation():
    from blockwise.costs import DelayTable
    inst = generate(4)
    tr = nominal_trains(inst)
    table = DelayTable(tr, inst.horizon)
    base = dispatch(tr)[1][:, -1]
    w = np.array([t.weight for t in tr])
    rng = np.random.default_rng(0)
    est, sim = [], []
    for _ in range(60):
        b = ("DN" if rng.random() < .5 else "UP", int(rng.integers(11)), int(rng.integers(600, 9000)))
        b = (*b, b[2] + int(rng.integers(45, 200)), bool(rng.random() < .4), False)
        est.append(float(table.cost(b[0], b[1], b[2], b[3], b[4], b[5])))
        sim.append(float(((dispatch(tr, Closures.from_blocks([b]))[1][:, -1] - base) * w).sum()))
    assert np.corrcoef(est, sim)[0, 1] > .9
