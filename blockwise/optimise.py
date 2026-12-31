"""CP-SAT block planner. One model serves the normal and the robust plan.

1. Bundles: on each line and section, every set of up to three mutually compatible jobs is a possible block.
2. Columns: each bundle gets its cheapest start times per day. Every column is priced in advance (delay, booked minutes,
   expected overrun), so all non-linear train effects sit in constants.
3. CP-SAT picks at most one column per job subject to track, crew, machine, travel, shift, signal and deadline rules.

Normal plan : durations = P50, traffic = timetable. No uncertainty.
Robust plan : cost of a column = mean + CVaR of its delay over sampled durations, late trains and surprise freight,
              and crews, machines, track and critical deadlines are protected up to a chosen guard quantile.
"""
from __future__ import annotations

import time
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field, replace
from itertools import combinations
from zlib import crc32

import numpy as np
from ortools.sat.python import cp_model

from .config import CREW_DAY, DAY, GRID, MAX_BLOCK, MOVED, OVERDUE, SETUP, PlannerConfig
from .costs import DelayTable
from .inputs import clean
from .instance import Instance, Job, compatible
from .log import event
from .models import load
from .plan import Block, Plan, ceil5, duty_windows
from .traffic import nominal_trains, publish, sample_traffic

TRAFFIC_SCENARIOS = 8
SHORTFALL = 3000          # price of leaving out any job when the full workload is required
FLAT_ALLOWANCE = 1.2      # used only when the duration model is switched off


@dataclass
class Context:
    """State of the world for re-planning. The default means planning from scratch."""
    now: int = 0
    frozen: list[Block] = field(default_factory=list)                 # blocks that may no longer change
    published: dict[str, int] = field(default_factory=dict)           # job -> published start
    unavailable: dict[str, list] = field(default_factory=dict)        # crew/machine -> [(from, to)]
    closed: list[tuple] = field(default_factory=list)                 # (line, section, from, to): no blocks allowed
    keep_columns: list[Block] = field(default_factory=list)           # published blocks offered back to the solver


@dataclass
class Column:
    jobs: tuple[Job, ...]
    start: int
    booked: int
    level: float
    delay: float
    burst: float
    cost: float
    guard: int = 0          # crews, machines and track count as busy until here, at least the booked end

    @property
    def end(self):
        return self.start + self.booked


def bundles(jobs: list[Job], sharing: bool = True, max_size: int = 3) -> list[tuple[Job, ...]]:
    seg = defaultdict(list)
    for j in jobs:
        seg[j.line, j.section].append(j)
    out: list[tuple[Job, ...]] = []
    for js in seg.values():
        out += [(j,) for j in js]
        if sharing:
            for n in range(2, max_size + 1):
                out += [c for c in combinations(js, n) if all(compatible(a, b) for a, b in combinations(c, 2))]
    return out


class Beliefs:
    """Everything the planner believes: failure probability, duration samples and traffic scenarios."""

    def __init__(self, inst: Instance, cfg: PlannerConfig):
        risk, dur = load()
        jobs, self.repaired = clean(inst.jobs)
        if self.repaired:
            event("sensor values replaced", 30, seed=inst.seed, jobs=len(self.repaired))
        rng = np.random.default_rng([inst.seed, cfg.seed, 5])
        self.robust = cfg.mode == "robust"
        self.p = risk.predict(jobs) if cfg.use_risk_model else np.full(len(jobs), risk.base_rate)
        self.pos = {j.id: i for i, j in enumerate(jobs)}
        k = 400
        req = np.array([j.duration for j in jobs], float)
        if cfg.use_duration_model:
            # one random stream per job: adding a job must not change what we believe about the others
            u = np.column_stack([np.random.default_rng([inst.seed, cfg.seed, crc32(j.id.encode())]).random(k)
                                 for j in jobs])
            self.dur = dur.sample(jobs, u)
            self.q = dur.quantiles(jobs)
            for i, j in enumerate(jobs):                 # little is known about this job: widen its range by 15 %
                if len(self.repaired.get(j.id, ())) >= 3:
                    mid = np.median(self.dur[:, i])
                    self.dur[:, i] = np.maximum(self.dur[:, i], mid + 1.15 * (self.dur[:, i] - mid))
        else:
            self.dur, self.q = np.tile(req, (k, 1)), None  # type: ignore[assignment]
        self.flat = not cfg.use_duration_model
        if self.robust:
            traffics = [sample_traffic(rng, inst) for _ in range(TRAFFIC_SCENARIOS)]
        else:
            traffics = [nominal_trains(inst)]
        self.tables = [DelayTable(inst.net, t, inst.horizon) for t in traffics]
        self.k = cfg.scenarios

    def bundle_minutes(self, b) -> np.ndarray:
        return self.dur[:, [self.pos[j.id] for j in b]].max(axis=1) + SETUP * (len(b) - 1)

    def booked(self, minutes, level) -> int:
        x = minutes[0] * FLAT_ALLOWANCE if self.flat else np.quantile(minutes, level)
        return ceil5(x)


def postpone_cost(inst: Instance, bel: Beliefs, cfg: PlannerConfig) -> dict[str, float]:
    """Price of leaving a job out. With `full_workload` every job also carries SHORTFALL, so work is dropped only when
    it cannot fit. A price per job keeps the LP relaxation tight; one constraint on the total number did not."""
    extra = SHORTFALL if cfg.full_workload else 0
    return {j.id: extra + cfg.weights.risk * (float(bel.p[i]) * j.consequence
                                              + OVERDUE[j.priority] * (1 + j.carried))
            for i, j in enumerate(inst.jobs)}


def _cvar(x, share=.1):
    n = max(1, int(round(x.shape[1] * share)))
    return np.partition(x, -n, axis=1)[:, -n:].mean(axis=1)


def price(b, starts, bel: Beliefs, cfg: PlannerConfig):
    """Delay cost of bundle b at every start time."""
    j0 = b[0]
    power, disc = any(j.power_off for j in b), any(j.disconnect for j in b)
    m = bel.bundle_minutes(b)
    if not bel.robust:
        d = bel.booked(m, cfg.point_level)
        return cfg.weights.delay * bel.tables[0].cost(j0.line, j0.section, starts, starts + d, power, disc)
    work = m[:bel.k]
    n = len(bel.tables)
    cost = np.empty((len(starts), len(work)))
    s = starts[:, None]
    for t, table in enumerate(bel.tables):
        cost[:, t::n] = table.cost(j0.line, j0.section, np.broadcast_to(s, (len(starts), len(work[t::n]))),
                                   s + work[t::n], power, disc)
    return cfg.weights.delay * ((1 - cfg.cvar) * cost.mean(axis=1) + cfg.cvar * _cvar(cost))


def columns(inst: Instance, bel: Beliefs, cfg: PlannerConfig, ctx: Context, post: dict,
            quotes: dict | None = None) -> list[Column]:
    jobs = [j for j in inst.jobs if j.id not in {x for f in ctx.frozen for x in f.jobs}]
    first = -(-max(0, int(ctx.now)) // GRID) * GRID
    grid = np.arange(first, inst.horizon, GRID)
    keep = {(tuple(sorted(b.jobs)), b.start): b for b in ctx.keep_columns}
    out = []
    for b in bundles(jobs, cfg.sharing):
        key = tuple(sorted(j.id for j in b))
        extra = [s for (k, s) in keep if k == key and s >= ctx.now]
        starts = np.unique(np.concatenate([grid, extra])) if extra else grid
        if not len(starts):
            continue
        delay = price(b, starts, bel, cfg)
        minutes = bel.bundle_minutes(b)
        crit = any(j.critical for j in b)
        q = cfg.book_level if bel.robust else cfg.point_level
        n = min(MAX_BLOCK, bel.booked(minutes, q))
        if n == MAX_BLOCK and len(b) > 1:       # only a single long job may be capped at the 4-hour limit
            continue
        keep_free = bel.booked(minutes, cfg.crew_guard) if cfg.crew_guard else 0
        rel = max(j.release for j in b)
        due = min((j.deadline for j in b if j.critical), default=inst.horizon)
        ok = (starts >= rel) & (starts + n <= inst.horizon) & (starts + max(n, keep_free) <= due)
        burst = float(np.maximum(minutes - n, 0).mean()) if bel.robust else 0.0
        late_cost = sum((.5 * post[j.id] * (starts + n > j.deadline) for j in b), np.zeros(len(starts)))
        total = delay + cfg.weights.block_min * n + cfg.weights.burst_min * burst + late_cost
        total = total + sum((cfg.weights.change * (np.abs(starts - ctx.published[j.id]) > MOVED)
                             for j in b if j.id in ctx.published), np.zeros(len(starts)))
        if len(b) == 1 and quotes is not None:      # remember real prices for explanations, before pruning
            for i in _pick(starts, total, ok, 1, set()):
                c = Column(b, int(starts[i]), n, q, float(delay[i]), burst, float(total[i]))
                if _allowed(c, inst, ctx):
                    quotes[b[0].id].append(c)
        if not crit:                      # dominance: never pay more than for postponing all jobs in b
            miss = sum(post[j.id] + (cfg.weights.drop if j.id in ctx.published else 0) for j in b)
            ok &= total < miss
        for i in _pick(starts, total, ok, cfg.slots_per_day, set(extra)):
            c = Column(b, int(starts[i]), n, q, float(delay[i]), burst, float(total[i]),
                       int(starts[i]) + max(n, keep_free))
            if _allowed(c, inst, ctx):
                out.append(c)
    return out


def _pick(starts, cost, ok, per_day, always):
    """Cheapest starts of each day, at least an hour apart so that crews keep real alternatives."""
    chosen = [i for i, s in enumerate(starts) if s in always and ok[i]]
    day = starts // DAY
    for d in np.unique(day[ok]):
        idx = np.flatnonzero(ok & (day == d))
        got: list[int] = []
        for i in idx[np.argsort(cost[idx], kind="stable")]:
            if all(abs(starts[i] - starts[g]) >= 60 for g in got):
                got.append(i)
                if len(got) == per_day:
                    break
        chosen += got
    return sorted(set(chosen))


def _allowed(c: Column, inst: Instance, ctx: Context) -> bool:
    """Compatibility of a column with everything already fixed."""
    j0 = c.jobs[0]
    res = {r for j in c.jobs for r in (j.crew, j.machine) if r}
    for r in res:
        if any(c.start < b and a < c.end for a, b in ctx.unavailable.get(r, ())):
            return False
    if any((j0.line, j0.section) == (line, s) and c.start < b and a < c.end for line, s, a, b in ctx.closed):
        return False
    disc = any(j.disconnect for j in c.jobs)
    for f in ctx.frozen:
        if f.section == j0.section and c.start < f.end and f.start < c.end:
            if f.line == j0.line or (disc and f.disconnect):
                return False
        fres = {r for x in f.jobs for r in (inst.job(x).crew, inst.job(x).machine) if r}
        if res & fres:
            gap = inst.net.travel_min(f.section, j0.section)
            if c.start < f.end + gap and f.start < c.end + gap:
                return False
    return True


def _at_most_one(m, items):
    """items: (start, end, literal). Adds one clique per distinct start; enough to forbid every overlap."""
    items = sorted(items, key=lambda t: t[0])
    active: list[tuple] = []
    for i, (s, e, v) in enumerate(items):
        active = [(a, b, w) for a, b, w in active if b > s] + [(s, e, v)]
        if len(active) > 1 and (i + 1 == len(items) or items[i + 1][0] != s):
            m.add_at_most_one([w for _, _, w in active])


def _travel_cliques(m, cols, x, ids, a, b, gap):
    """Exact travel rule between sections a and b for one crew or machine, written as at-most-one cliques.

    For every start time t at b: a column at a that ends in (t - gap, t] clashes with every column at b starting
    at t. Columns at a that contain a common point also clash with each other, so they go into one clique."""
    at_a = sorted((c for c in ids if cols[c].jobs[0].section == a), key=lambda i: cols[i].guard)
    at_b = defaultdict(list)
    for i in ids:
        if cols[i].jobs[0].section == b:
            at_b[cols[i].start].append(i)
    ends = [cols[i].guard for i in at_a]
    for t, js in at_b.items():
        left = at_a[bisect_right(ends, t - gap):bisect_right(ends, t - 15)]
        while left:
            point = cols[left[0]].guard
            clique = [i for i in left if cols[i].start < point]
            m.add_at_most_one([x[i] for i in js + clique])
            left = [i for i in left if cols[i].start >= point]


def _model(inst, cols, post, cfg, ctx, soft_critical):
    m = cp_model.CpModel()
    x = [m.new_bool_var(f"x{i}") for i in range(len(cols))]
    frozen = {j for f in ctx.frozen for j in f.jobs}
    by_job, by_res, by_seg, by_disc = (defaultdict(list) for _ in range(4))
    crew_day = defaultdict(list)
    for i, c in enumerate(cols):
        j0 = c.jobs[0]
        by_seg[j0.line, j0.section].append((c.start, c.guard, x[i]))
        if any(j.disconnect for j in c.jobs):
            by_disc[j0.section].append((c.start, c.guard, x[i]))
        for j in c.jobs:
            by_job[j.id].append(i)
            for w in duty_windows(c.start):
                crew_day[j.crew, w].append(c.booked * x[i])
            for r in (j.crew, j.machine):
                if r:
                    by_res[r].append(i)
    cost = [round(c.cost) * x[i] for i, c in enumerate(cols)]
    done = {}
    for j in inst.jobs:
        if j.id in frozen:
            continue
        ids = by_job.get(j.id, [])
        d = done[j.id] = m.new_bool_var(f"done_{j.id}")
        m.add_exactly_one([x[i] for i in ids] + [d.negated()])
        miss = post[j.id] + (cfg.weights.drop if j.id in ctx.published else 0)
        if j.critical:
            if soft_critical:
                miss += 1e6
            else:
                m.add(d == 1)
        cost.append(round(miss) * d.negated())
    for items in [*by_seg.values(), *by_disc.values()]:
        _at_most_one(m, items)
    for ids in by_res.values():      # crews and machines: 15 min minimum changeover everywhere
        _at_most_one(m, [(cols[i].start, cols[i].guard + 15, x[i]) for i in ids])
    used: dict = defaultdict(int)
    for f in ctx.frozen:
        for j in f.jobs:
            for w in duty_windows(f.start):
                used[inst.job(j).crew, w] += f.end - f.start
    for (crew, day), terms in crew_day.items():
        m.add(sum(terms) <= max(0, CREW_DAY - used[crew, day]))
    m.minimize(sum(cost))
    return m, x, by_res


def _clashes(cols, chosen, by_res, travel) -> set:
    """(resource, section, section) triples whose travel time is violated by the chosen columns."""
    on = set(chosen)
    out = set()
    for r, ids in by_res.items():
        use = sorted((i for i in ids if i in on), key=lambda i: cols[i].start)
        for i, k in zip(use, use[1:]):
            a, b = cols[i].jobs[0].section, cols[k].jobs[0].section
            if cols[k].start < cols[i].guard + travel(a, b):
                out.add((r, a, b))
    return out


class _Problem:
    """Exact feasibility and objective of a set of columns. Used to build and repair full plans."""

    def __init__(self, inst, cols, post, cfg, ctx, soft_critical):
        self.cols, self.cfg, self.travel = cols, cfg, inst.net.travel_min
        self.res = [{r for j in c.jobs for r in (j.crew, j.machine) if r} for c in cols]
        self.disc = [any(j.disconnect for j in c.jobs) for c in cols]
        frozen = {j for f in ctx.frozen for j in f.jobs}
        self.miss = {j.id: round(post[j.id] + (cfg.weights.drop if j.id in ctx.published else 0)
                                 + (1e6 if j.critical else 0)) for j in inst.jobs if j.id not in frozen}
        self.soft = soft_critical
        self.critical = {j.id for j in inst.jobs if j.critical and j.id in self.miss}
        self.used0: dict = defaultdict(int)
        for f in ctx.frozen:
            for j in f.jobs:
                for w in duty_windows(f.start):
                    self.used0[inst.job(j).crew, w] += f.end - f.start
        self.value = [sum(self.miss[j.id] for j in c.jobs) - round(c.cost) for c in cols]

    def clash(self, i, k) -> bool:
        a, b = self.cols[i], self.cols[k]
        sa, sb = a.jobs[0], b.jobs[0]
        if sa.section == sb.section and a.start < b.guard and b.start < a.guard and (
                sa.line == sb.line or (self.disc[i] and self.disc[k])):
            return True
        if self.res[i].isdisjoint(self.res[k]):
            return False
        gap = self.travel(sa.section, sb.section)
        return a.start < b.guard + gap and b.start < a.guard + gap

    def build(self, prefer=()) -> set[int]:
        """Greedy plan: preferred columns first, then the best value per booked minute."""
        order = sorted(prefer, key=lambda i: -self.value[i])
        order += sorted(range(len(self.cols)), key=lambda i: -self.value[i] / self.cols[i].booked)
        got: list[int] = []
        jobs: set[str] = set()
        hours = dict(self.used0)
        for i in order:
            c = self.cols[i]
            if self.value[i] <= 0 or any(j.id in jobs for j in c.jobs):
                continue
            keys = [(j.crew, w) for j in c.jobs for w in duty_windows(c.start)]
            if any(hours.get(k, 0) + c.booked > CREW_DAY for k in keys) or any(self.clash(i, k) for k in got):
                continue
            got.append(i)
            jobs |= {j.id for j in c.jobs}
            for k in keys:
                hours[k] = hours.get(k, 0) + c.booked
        return set(got)

    def objective(self, sol) -> float | None:
        """None if a critical job is missing while deadlines are hard."""
        jobs = {j.id for i in sol for j in self.cols[i].jobs}
        if not self.soft and not self.critical <= jobs:
            return None
        return (sum(round(self.cols[i].cost) for i in sol) + sum(v for j, v in self.miss.items() if j not in jobs))


@dataclass
class _Result:
    status: str                # OPTIMAL / FEASIBLE / INFEASIBLE / UNKNOWN
    chosen: set | None
    objective: float = 0.0
    bound: float = 0.0
    rounds: int = 0


def _solve(inst, cols, post, cfg, ctx, soft_critical, limit) -> _Result:
    """Solve with travel rules added lazily: only crews and machines whose travel some
    solution violates get their full set of travel rules.

    Every round is a relaxation, so its bound stays valid. After each round the solution is repaired into a fully
    feasible plan, which is both the next hint and the answer if time runs out."""
    m, x, by_res = _model(inst, cols, post, cfg, ctx, soft_critical)
    prob = _Problem(inst, cols, post, cfg, ctx, soft_critical)
    t0, added, rounds, bound = time.perf_counter(), set(), 0, 0.0
    best, best_obj = None, None

    def offer(sol):
        nonlocal best, best_obj
        obj = prob.objective(sol)
        if obj is not None and (best_obj is None or obj < best_obj):
            best, best_obj = sol, obj

    def add_travel(resources):
        for r in resources:                      # this crew or machine is contested: add all its travel rules
            secs = sorted({cols[i].jobs[0].section for i in by_res.get(r, ())})
            for p in secs:
                for q in secs:
                    if p != q and (r, p, q) not in added:
                        added.add((r, p, q))
                        _travel_cliques(m, cols, x, by_res[r], p, q, inst.net.travel_min(p, q))

    offer(prob.build())
    if cfg.full_workload:                        # crowded weeks: every crew and machine is contested
        add_travel(sorted(by_res))
    while True:
        rounds += 1
        left = limit - (time.perf_counter() - t0)
        if left < 1 and rounds > 1:
            break
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = max(1.0, left)
        s.parameters.num_workers = cfg.workers
        s.parameters.random_seed = cfg.seed
        s.parameters.linearization_level = 2
        s.parameters.relative_gap_limit = cfg.gap
        m.clear_hints()
        if best is not None:
            for i, v in enumerate(x):
                m.add_hint(v, i in best)
        st = s.solve(m)
        if st == cp_model.INFEASIBLE:
            return _Result("INFEASIBLE", None, rounds=rounds)
        bound = max(bound, s.best_objective_bound)
        if st == cp_model.UNKNOWN:
            break
        sol = {i for i, v in enumerate(x) if s.boolean_value(v)}
        new = _clashes(cols, sol, by_res, inst.net.travel_min) - added
        if not new:
            offer(sol)
            break
        offer(prob.build(sol))
        add_travel(sorted({r for r, _, _ in new}))
    if best is None or best_obj is None:
        return _Result("UNKNOWN", None, rounds=rounds)
    ok = best_obj - bound <= (cfg.gap + .001) * max(1.0, abs(best_obj))
    return _Result("OPTIMAL" if ok else "FEASIBLE", best, best_obj, bound, rounds)


def optimise(inst: Instance, cfg: PlannerConfig | None = None, ctx: Context | None = None,
             name: str | None = None) -> Plan:
    cfg, ctx = cfg or PlannerConfig(), ctx or Context()
    t0 = time.perf_counter()
    bel = Beliefs(inst, cfg)
    post = postpone_cost(inst, bel, cfg)
    quotes: dict[str, list] = defaultdict(list)
    cols = columns(inst, bel, cfg, ctx, post, quotes)
    built = time.perf_counter() - t0
    r = _solve(inst, cols, post, cfg, ctx, False, cfg.time_limit)
    invalid = None
    if r.chosen is None:
        invalid = ("proved infeasible for the generated options" if r.status == "INFEASIBLE"
                   else "no plan found within the time limit")
        r = _solve(inst, cols, post, cfg, ctx, True, cfg.time_limit)
    return _assemble(inst, [cols[i] for i in r.chosen or ()], ctx, bel, post, quotes, r, invalid,
                     name or cfg.mode, t0, built, len(cols))


def _assemble(inst, chosen, ctx, bel, post, quotes, r, invalid, name, t0, built, n_cols) -> Plan:
    """Turn chosen columns into a published plan with the facts that explanations need."""
    blocks = [*ctx.frozen]
    for n, c in enumerate(sorted(chosen, key=lambda c: (c.start, c.jobs[0].id)), 1):
        j0 = c.jobs[0]
        blocks.append(Block(f"B{n:03d}" if not ctx.frozen else f"R{n:03d}", j0.section, j0.line, c.start, c.end,
                            [j.id for j in c.jobs], any(j.power_off for j in c.jobs),
                            any(j.disconnect for j in c.jobs), c.level,
                            {"p50": int(np.quantile(bel.bundle_minutes(c.jobs), .5)),
                             "delay": round(c.delay, 1), "burst_min": round(c.burst, 1), "total": round(c.cost, 1)}))
    done = {j for b in blocks for j in b.jobs}
    evidence = _evidence(inst, quotes, bel, post)
    un = {}
    for j in inst.jobs:
        if j.id in done:
            continue
        ev = evidence[j.id]
        if ev["cheapest_slot"] is None:
            un[j.id] = "no slot satisfies the hard rules"
        elif ev["cheapest_slot"]["cost"] >= ev["postpone_cost"]:
            un[j.id] = (f"cheapest slot costs {ev['cheapest_slot']['cost']:.0f}, "
                        f"postponing costs {ev['postpone_cost']:.0f}")
        else:
            un[j.id] = "its affordable slots clash with crews, machines or track given to more valuable work"
    status = r.status
    missed = [j.id for j in inst.jobs if j.critical and j.id not in done]
    if invalid and missed:
        status = "NO_VALID_PLAN"
    obj, bound = r.objective, r.bound
    plan = Plan(name, inst.seed, status, sorted(blocks, key=lambda b: b.start), un, {
        "seconds": time.perf_counter() - t0, "build_seconds": built, "objective": obj, "bound": bound,
        "gap": max(0.0, (obj - bound) / max(1.0, abs(obj))), "columns": n_cols, "rounds": r.rounds,
        "invalid_reason": invalid if missed else None, "missed_critical": missed, "evidence": evidence})
    publish(inst, plan)
    event("plan solved", planner=name, corridor=inst.corridor, seed=inst.seed, status=status, blocks=len(blocks),
          left_out=len(un), seconds=round(plan.solver["seconds"], 2), gap=round(plan.solver["gap"], 4), columns=n_cols)
    return plan


def _evidence(inst, quotes, bel, post) -> dict:
    """Facts about each job that explanations may quote."""
    best: dict[str, dict] = defaultdict(dict)
    for jid, cs in quotes.items():
        for c in cs:
            if c.start not in best[jid] or c.cost < best[jid][c.start].cost:
                best[jid][c.start] = c
    out = {}
    for i, j in enumerate(inst.jobs):
        top = sorted(best[j.id].values(), key=lambda c: c.cost)[:4]
        slot = [{"start": c.start, "end": c.end, "cost": round(c.cost, 1), "delay": round(c.delay, 1)} for c in top]
        out[j.id] = {"p_fail_14d": round(float(bel.p[i]), 4), "postpone_cost": round(post[j.id], 1),
                     "requested_min": j.duration,
                     "p50_min": round(float(bel.q[i, 3]), 1) if bel.q is not None else None,
                     "p80_min": round(float(bel.q[i, 6]), 1) if bel.q is not None else None,
                     "p90_min": round(float(bel.q[i, 7]), 1) if bel.q is not None else None,
                     "cheapest_slot": slot[0] if slot else None, "alternatives": slot}
    return out


def normal(inst, **kw) -> Plan:
    """Optimised plan that ignores uncertainty: P50 durations, timetable traffic."""
    return optimise(inst, replace(PlannerConfig(), mode="normal", **kw), name="normal")


def padded(inst, level: float = .8, **kw) -> Plan:
    """The cheap alternative to robust optimisation: the normal planner with every duration padded to one quantile."""
    return optimise(inst, replace(PlannerConfig(), mode="normal", point_level=level, **kw),
                    name="padded")


def robust(inst, guard: float = .9, **kw) -> Plan:
    """Prices options over sampled weeks and keeps crews, machines and track free until the `guard` quantile."""
    return optimise(inst, replace(PlannerConfig(), mode="robust", crew_guard=guard, **kw), name="robust")


def light_robust(inst, weight: float = 2.0, **kw) -> Plan:
    """Light robustness (Fischetti & Monaci 2009) in weighted form: the nominal plan's cost plus `weight` for every
    minute by which a block's P95 finish is left unprotected. Each option may protect up to P50, P70, P85 or P95."""
    cfg = replace(PlannerConfig(), mode="normal", **kw)
    t0 = time.perf_counter()
    bel = Beliefs(inst, cfg)
    post = postpone_cost(inst, bel, cfg)
    cols = []
    for c in columns(inst, bel, cfg, Context(), post):
        minutes = bel.bundle_minutes(c.jobs)
        want = max(c.booked, bel.booked(minutes, .95))
        due = min((j.deadline for j in c.jobs if j.critical), default=10**9)
        for keep in sorted({max(c.booked, bel.booked(minutes, q)) for q in (.5, .7, .85, .95)}):
            if c.start + keep <= due:
                cols.append(replace(c, guard=c.start + keep, cost=c.cost + weight * (want - keep)))
    r = _solve(inst, cols, post, cfg, Context(), False, cfg.time_limit)
    if r.chosen is None:
        return optimise(inst, cfg, name="light")
    return _assemble(inst, [cols[i] for i in r.chosen], Context(), bel, post, {}, r, None, "light", t0, 0.0, len(cols))
