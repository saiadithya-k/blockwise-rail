"""Fault injection: break a valid plan in every way the rules forbid and demand that the checker notices."""
import ast
import copy
from pathlib import Path

import pytest

from blockwise.checker import RULES, check
from blockwise.config import DAY
from blockwise.optimise import normal
from blockwise.plan import Plan


def rules(inst, plan):
    return {v.rule for v in check(inst, plan)}


@pytest.fixture
def plan(week):
    return copy.deepcopy(week[2])


def test_valid_plans_are_clean(week):
    inst, n, r = week
    assert check(inst, n) == [] and check(inst, r) == []
    assert check(inst, Plan.from_dict(r.to_dict())) == []


def _train_in(plan, block, electric=True):
    return next(t for t in plan.trains if t["line"] == block.line and t["electric"] == electric
                and len(t["path"]) == 10)


def test_s1_train_inside_block(week, plan):
    b = plan.blocks[3]
    t = _train_in(plan, b)
    k = next(i for i, p in enumerate(t["path"]) if p[0] == b.section)
    t["path"][k][1:] = [b.start + 5, b.start + 12]
    assert "S1" in rules(week[0], plan)


def test_s2_electric_train_under_dead_wire(week, plan):
    zones = week[0].net.power_zone
    b = next(b for b in plan.blocks if b.power_off and zones.count(zones[b.section]) > 1)
    s = next(s for s, z in enumerate(zones) if z == zones[b.section] and s != b.section)
    t = _train_in(plan, b)
    k = next(i for i, p in enumerate(t["path"]) if p[0] == s)
    t["path"][k][1:] = [b.start + 5, b.start + 12]
    assert "S2" in rules(week[0], plan)


@pytest.mark.parametrize("rule,res", [("S3", "crew"), ("S4", "machine")])
def test_s3_s4_double_booking(week, plan, rule, res):
    inst = week[0]
    pairs = [(a, b) for a in plan.blocks for b in plan.blocks if a.section != b.section
             and {getattr(inst.job(j), res) for j in a.jobs} & {getattr(inst.job(j), res) for j in b.jobs} - {None}]
    a, b = pairs[0]
    length = b.end - b.start
    b.start = a.end + 5                # no time to travel
    b.end = b.start + length
    assert rule in rules(inst, plan)


def test_s5_ohe_work_without_power_block(week, plan):
    next(b for b in plan.blocks if b.power_off).power_off = False
    assert "S5" in rules(week[0], plan)


def test_s6_incompatible_and_misplaced(week, plan):
    a, b = plan.blocks[0], next(b for b in plan.blocks[1:] if b.section != plan.blocks[0].section)
    a.jobs = a.jobs + b.jobs
    plan.blocks.remove(b)
    assert "S6" in rules(week[0], plan)


def test_s7_critical_deadline(week, plan):
    inst = week[0]
    crit = next(j for j in inst.jobs if j.critical)
    b = plan.block_of(crit.id)
    shift = crit.deadline - b.start
    b.start, b.end = b.start + shift, b.end + shift
    assert "S7" in rules(inst, plan)


def test_s8_overlapping_blocks(tiny, job):
    inst = tiny(job("A"), job("B", "TAMPING", crew="ENG-2", machine="TAMPER-1", minutes=100))
    p = normal(inst)
    a, b = p.block_of("A"), p.block_of("B")
    a.start, a.end = b.start + 10, b.start + 80
    assert "S8" in rules(inst, p)


def test_s9_length(week, plan):
    plan.blocks[0].end = plan.blocks[0].start + 300
    assert "S9" in rules(week[0], plan)
    plan.blocks[0].end = plan.blocks[0].start + 5
    assert "S9" in rules(week[0], plan)


def test_s10_lost_and_duplicate_jobs(week, plan):
    gone = plan.blocks.pop()
    assert "S10" in rules(week[0], plan)
    plan.blocks += [gone, copy.deepcopy(gone)]
    assert "S10" in rules(week[0], plan)


def test_s11_outside_horizon(week, plan):
    b = plan.blocks[-1]
    b.start, b.end = 7 * DAY - 10, 7 * DAY + 90
    assert "S11" in rules(week[0], plan)


def test_s12_crew_hours_across_midnight(tiny, job):
    """Eight hours before midnight and more after it broke version 1's calendar-day rule."""
    inst = tiny(*(job(f"J{i}", "BALLAST_CLEANING", section=i % 3, machine="BCM-1", minutes=180) for i in range(3)))
    p = normal(inst)
    for i, b in enumerate(sorted(p.blocks, key=lambda b: b.start)):
        b.start = DAY - 400 + i * 300
        b.end = b.start + 200
    assert "S12" in rules(inst, p)


def test_s13_disconnection(tiny, job):
    inst = tiny(job("A", "POINT_MACHINE", crew="SNT-1"), job("B", "TRACK_CIRCUIT", crew="SNT-2", section=1, line="UP"))
    p = normal(inst)
    a, b = p.block_of("A"), p.block_of("B")
    assert check(inst, p) == []
    a.start, a.end = b.start, b.end + 10
    assert "S13" in rules(inst, p)
    a.disconnect = False
    assert "S13" in rules(inst, p)


def test_s14_two_trains_in_one_section(week, plan):
    a, b = [t for t in plan.trains if t["line"] == "DN" and len(t["path"]) == 10][:2]
    b["path"] = copy.deepcopy(a["path"])
    assert "S14" in rules(week[0], plan)
    plan.trains = []
    assert "S14" in rules(week[0], plan)


def test_every_rule_has_a_fault_test():
    src = Path(__file__).read_text()
    assert all(f'"{r}"' in src for r in RULES)


def _imports(module):
    tree = ast.parse((Path(__file__).parents[1] / "blockwise" / f"{module}.py").read_text())
    return {a for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
            for a in [n.module or "", *(x.name for x in n.names)]}


def test_checker_is_independent_of_the_planners():
    assert not _imports("checker") & {"optimise", "baselines", "costs", "traffic", "replan", "simulate", "models"}


@pytest.mark.parametrize("module", (
    "optimise", "baselines", "costs", "traffic", "replan", "horizon", "risk", "duration", "reliability", "execution", "inputs"))
def test_planners_cannot_see_the_hidden_world(module):
    assert not _imports(module) & {"world", "simulate"}
