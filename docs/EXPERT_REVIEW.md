# Expert review pack

**Status: no expert has reviewed this project yet.** Send the text below to one railway professional or professor. Paste their real answers into the last section, with their permission. Never write feedback that nobody gave.

## Message to send

> Dear [name],
>
> I am a student working alone on a project about planning railway maintenance blocks in India, and I would value your correction. It takes about ten minutes. Everything about maintenance in it is simulated, and it is not connected to any railway system. The summary and ten questions are below. Short answers, or "this is wrong because...", would help me most.
>
> Thank you,
> [your name]

## One-page summary

**Problem.** Track, overhead-electric and signal departments need line closures. If a block overruns, the crew and the machine reach the next one late, and the weekly plan falls apart.

**What it does.** For a chosen double-line corridor and week it decides which jobs to do, when, together with which others, and how much time to keep free. It predicts how likely the whole week is to hold and explains every decision. A person accepts or rejects.

**Real data.** Stations and train times from a public timetable copy of about 2016; daily lateness per zone from public running records of September 2024.

**Simulated data.** Jobs, asset condition, crews, machines, freight trains, job durations and overruns.

**Hard rules in code.** No train in a blocked section; no electric train under a power block; no crew or machine in two places, travel included; compatible jobs only in shared blocks; at most 8 crew hours in 24; at most 4 hours per block; critical deadlines met or the plan is declared invalid.

**Main simplifications.** No single-line working or diversions; unlimited waiting room at stations; a fixed 20 minutes plus 40 km/h for crew travel; blocks refused if more than 30 minutes late.

## Ten questions

1. How is the length of a block really decided, and who changes it?
2. How often do blocks run over, by how much, and what is the usual cause?
3. When a block starts late, what does control do: shorten it, shift it, or cancel it? Is 30 minutes a sensible limit?
4. Which jobs may share a block, and which pairs in my list are wrong?
5. How often is single-line working used during blocks, and how much delay does it avoid?
6. How far do crews and machines such as tampers and tower wagons travel between blocks in a day?
7. Which duty and rest rules apply to block staff besides an 8-hour limit?
8. Would "at most 15 % of weeks fail" be a useful promise? What would you call a failed week?
9. What would you need to see before you trusted a suggested plan, even for a silent trial?
10. Which data do departments already record that could replace my simulated durations?

## Feedback received

None yet.
