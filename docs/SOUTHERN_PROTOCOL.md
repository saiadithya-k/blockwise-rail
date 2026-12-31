# Southern Railway study: rules fixed before the run

Written and committed on 31 December 2026 before any of these weeks was planned.

## Corridors

24 corridors that together cover the main double-line routes of Southern Railway without overlap. Double track was taken from the line tables of Wikipedia
([Southern Railway zone](https://en.wikipedia.org/wiki/Southern_Railway_zone), [Tiruchirappalli division](https://en.wikipedia.org/wiki/Tiruchirappalli_railway_division)), not from the train-count guess used in the national study.
Single-line routes are left out because the planner cannot represent them: Rameswaram, Karur, Alappuzha coast, Thiruvananthapuram-Nagercoil and the branch lines.

## Study 1: do the national settings work here without any tuning?

- Seeds 6001, 6002, 6003 on all 24 corridors = 72 simulated weeks. Same simulator, equal work for all methods.
- **All settings are frozen from the national study.** Blockwise uses its live setting (guard 0.97, promise 15 %). Rivals use the setting that was cheapest nationally: padding 0.95, tuned greedy 0.8, light robustness 1.0. "As requested" and "no buffer" have no setting.
- This is the first independent test of the live setting, which had been calibrated on all 60 national weeks.
- **S1** Blockwise fails in at most 15 % of weeks on average. **S2** Blockwise costs less than padding. **S3** Blockwise costs less than tuned greedy. Unit: corridor. Wilcoxon test, Holm correction for S2 and S3.
- Four new corridors share track with corridors used for calibration (SRR-CLT, CLT-CAN, CAN-MAQ, KTYM-QLN). S1 is also reported for the other 20.

## Study 2: real blocks announced by Southern Railway

- 18 notices with place, date, start and end, from official notices and press reports. Three are construction or commissioning works and are listed but not analysed.
- Question: the planner prices a closure by the train delay it causes. **Does it find the hours cheap that Southern Railway really chose?**
- For each maintenance notice, the closure of the same length is priced at all 96 quarter-hours of the same weekday, with real passenger trains only and both lines closed. The rank of the real start is its share of cheaper alternatives (0 = cheapest hour of the day, 50 = no better than chance).
- Primary: mean rank over all 24 hours, one value per notice, Wilcoxon test against 50. Secondary: the same among starts from 06:00 to 18:00, because Southern Railway may prefer daylight for other reasons.
- Known weaknesses, stated in advance: few notices; all from the Chennai division; a notice is published only when passenger trains are changed, so easy blocks are missing; the timetable is from about 2016 and lacks part of the suburban trains.

## What happened (added after the run)

- **S1 met, S2 and S3 supported.** Numbers: `results/RESULTS.md`, section Southern Railway.
- 1.3 % failed weeks against a promise of 15 % means the frozen setting is **more careful than needed** here. The setting was not changed afterwards.
- **Real blocks, primary measure: not significant** (mean rank 30 ± 17, p = 0.061). Daytime starts: 22 ± 13, p = 0.002.
- **Added later:** one value per block section, because five notices lie around Gummidipundi. It gives 27 ± 22, p = 0.079. This is the strictest version.
- **Clear misses** are informative: Sullurupeta yard (22:00-01:30, rank 99) and Chennai Beach-Tambaram (10:30-15:30, rank 70). There the railway cancelled suburban trains, or worked at night when express trains pass. The model holds trains and never cancels them, and its timetable lacks part of the suburban service.
- Construction works rank 76-95. They need 9 to 11 hours and cannot follow quiet hours. This was not a planned comparison.
- Three of the 15 maintenance blocks last five or six hours, longer than the four-hour limit of the planner.
