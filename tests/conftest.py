import pytest

from blockwise.config import DAY, JOB_TYPES
from blockwise.instance import Instance, Job, generate
from blockwise.optimise import normal, robust

FEATS = dict(asset_age=15.0, gmt=40.0, days_since=150, defects=1, prev_failures=0, rain=0.0,
             crew_exp=0.6, machine_age=5.0, access=0.3)


def make_job(jid, type_="WELD_REPAIR", section=1, line="DN", crew="ENG-1", machine=None, minutes=60,
             deadline=7 * DAY, critical=False, release=0, priority=2, **feats):
    t = JOB_TYPES[type_]
    return Job(jid, t.dept, type_, section, line, minutes, release, deadline, critical, priority, crew, machine,
               t.power, t.disconnect, 0, t.consequence, {**FEATS, **feats})


@pytest.fixture
def job():
    return make_job


@pytest.fixture
def tiny():
    return lambda *jobs: Instance(1, list(jobs), [], 7)


@pytest.fixture(scope="session")
def week():
    """One small but complete instance with its two optimised plans."""
    inst = generate(21, n_jobs=30)
    return inst, normal(inst, time_limit=20), robust(inst, .9, time_limit=20)
