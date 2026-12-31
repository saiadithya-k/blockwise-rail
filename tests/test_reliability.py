"""The plan-level promise: does the calibration do what the theory says, even when predictions are wrong?"""
import numpy as np
import pytest

from blockwise.experiments import holm
from blockwise.inputs import clean
from blockwise.instance import generate
from blockwise.monitor import coverage, record
from blockwise.reliability import calibrate, calibrate_dial, pick, plan_for_target, saved_calibration


def fake_weeks(rng, n, optimism=0.0, dials=4):
    """Weeks of varying difficulty. True survival rises with the dial; the prediction is off by `optimism`."""
    hard = rng.normal(0, 1.0, (n, 1))
    z = 1.2 - hard + np.linspace(0, 2.2, dials)
    p = 1 / (1 + np.exp(-z))
    seen = np.clip(p + optimism * (1 - p) + rng.normal(0, .02, p.shape), 0, 1)
    return seen, 1 - p


def test_pick_takes_the_first_sufficient_dial():
    assert pick([.5, .8, .9], .75) == 1 and pick([.5, .8, .7], .95) == 1 and pick([.9, .8], 0) == 0


@pytest.mark.parametrize("optimism", [-.5, 0.0, .6])
@pytest.mark.parametrize("target", [.1, .2])
def test_guarantee_holds_even_with_biased_predictions(optimism, target):
    rng, got = np.random.default_rng(0), []
    for _ in range(300):
        pred, fail = fake_weeks(rng, 60, optimism)
        c = calibrate(pred, (rng.random(fail.shape) < fail).astype(float), target)
        tp, tf = fake_weeks(rng, 50, optimism)
        got.append(np.mean([tf[i, pick(tp[i], c.tau)] for i in range(50)]))
        if not c.certified:
            got[-1] = min(got[-1], target)           # the method says openly that it cannot promise anything here
    assert np.mean(got) <= target + .01


@pytest.mark.parametrize("target", [.1, .2])
def test_one_dial_keeps_its_promise(target):
    rng, got = np.random.default_rng(3), []
    dials = (1, 2, 3, 4)
    for _ in range(400):
        _, fail = fake_weeks(rng, 60)
        c = calibrate_dial((rng.random(fail.shape) < fail).astype(float), dials, target)
        _, tf = fake_weeks(rng, 50)
        f = tf[:, dials.index(c.dial)].mean()
        got.append(f if c.certified else min(f, target))
    assert np.mean(got) <= target + .01


def test_saved_calibration_never_promises_more_than_was_tested():
    assert saved_calibration(.17).target == .15 and saved_calibration(.15).certified
    assert not saved_calibration(.03).certified


def test_promise_is_dropped_when_the_settings_were_not_tested():
    inst = generate(1, n_jobs=8)
    assert plan_for_target(inst, .15, full_workload=True, time_limit=5)[0].solver["reliability"]["certified"]
    assert not plan_for_target(inst, .15, full_workload=False, time_limit=5)[0].solver["reliability"]["certified"]


def test_trusting_an_optimistic_model_breaks_the_target():
    rng = np.random.default_rng(1)
    tp, tf = fake_weeks(rng, 5000, .6)
    assert np.mean([tf[i, pick(tp[i], .85)] for i in range(5000)]) > .15


def test_little_history_is_not_certified():
    pred, fail = fake_weeks(np.random.default_rng(2), 5)
    assert not calibrate(pred, np.zeros_like(fail), .1).certified


def test_holm_correction():
    assert holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])


def test_bad_sensor_values_are_repaired_and_reported():
    jobs = generate(1).jobs[:3]
    jobs[0].features["asset_age"] = None
    jobs[1].features["rain"] = float("nan")
    jobs[2].features["days_since"] = -40
    fixed, bad = clean(jobs)
    assert bad == {jobs[0].id: ["asset_age"], jobs[1].id: ["rain"], jobs[2].id: ["days_since"]}
    assert all(np.isfinite(v) for j in fixed for v in j.features.values())
    assert jobs[0].features["asset_age"] is None          # the original record is left alone


def test_monitor_raises_the_alarm_when_forecasts_go_stale(tmp_path):
    good, stale = tmp_path / "good.jsonl", tmp_path / "stale.jsonl"
    actual = (44, 48, 52, 56, 60, 64, 68, 72, 84, 88)      # 5 of 10 within P50, 8 of 10 within P80
    for i in range(100):
        record("J", 60, 80, actual[i % 10], good)
        record("J", 60, 80, 85, stale)
    assert coverage(good)["status"] == "ok" and "retrain" in coverage(stale)["status"]
    assert "waiting" in coverage(tmp_path / "none.jsonl")["status"]
