# Changelog

## Security check, 1 January 2027

- Plan checks over the public API have a size limit.
- The site cannot be shown inside another page, and scripts and data may only come from known addresses.

## 2.2.0, 31 December 2026

- New design: porcelain and peacock green, one typeface, light and dark, a top bar and a map with moving trains.
- Reasons, job list and breakdown repair now sit beside the chart.
- Repair works directly on every saved week (checked on all 65), without solving first.
- Opens on the busiest day of the week.

## 2.1.1, 31 December 2026

- The live planner now runs online, as a Python function on Vercel next to the page.
- Repair no longer needs the server's memory: the page sends the plan, and the server rebuilds and checks it first.
- Hosted packages are pinned, so the saved models load instead of being retrained at each start.
- `render.yaml` stays as an untested option for Render.

## 2.1.0, 31 December 2026

- Southern Railway: 24 double-line corridors, independent test with frozen settings, 18 real block notices with sources.
- First comparison of the delay model with real decisions. Encouraging in daytime, not significant over 24 hours.
- Dashboard: Southern Railway map, real blocks on the train graph, evidence section.

## 2.0.0, 31 December 2026

- Any corridor in India instead of one; 41 tested.
- Real lateness; version 1 results withdrawn because its lateness was about six times too low.
- Tuned baselines, a published baseline, equal work for all, hypotheses fixed before testing.
- A tested promise for the whole week. Adaptive version tested and removed. Per-block buffers tested and removed.
- Greedy repair first, optimiser as fallback.
- Input repair, forecast monitoring, model versions, logs, metrics, type checking, stress suite.
- New dashboard with India map and guided demo.

Details with before and after numbers: `docs/AUDIT.md`.

## 1.0.0, 31 December 2026

- First version: one corridor, normal and robust optimiser, checker, simulator, explanations, dashboard.
