# System audit (from 2026-12-24)

Checked against the running demo stack (`make demo`). Severity: **high** = wrong or misleading in the presentation, **medium** = confusing or weak, **low** = cosmetic. Status: fixed, open, blocked.

| Id | Area | Finding | Severity | Effect on the presentation | Evidence | Fix | Status |
|---|---|---|---|---|---|---|---|
| A01 | mobile | The app of PR #41 did not compile its tests, had no icons, no CI and unlabelled data | high | App could not be shown | `flutter analyze` 20 issues, both test files failed | PR #41 | fixed, PR open |
| A02 | edge tests | Three tests depend on the speed of the runner or the clock | medium | Red CI at random | CI runs of #39, #41, #42 | PR #40 (first test; its lower limit still needs the count-based fix), PR #42 (the other two) | open |
| A03 | briefing | Every start reported one `fallback_webster_engaged` warning per light | medium | Briefing looked like a failure | Briefing of 03:41 | First contact is info; one alert per outage, in words | fixed |
| A04 | dashboard, Camera → twin | Raw SUMO edge ids, empty lane panel, no time series | medium | Not understandable | Screenshot | Street names, counted minutes, real against simulated | fixed |
| A05 | dashboard, Results | No entry point for a non-expert | medium | Audience lost | Screenshot | "The results in one minute", built from the results file, with the missed targets | fixed |
| A06 | dashboard | Page texts are English only; the language button changes the tab names and the title | medium | Mixed languages in a Turkish demo | `dashboard/src/lib/i18n.ts` | | open |
| A07 | demo cameras | Only SYNTHETIC cameras could be shown; recorded counts could not be selected | medium | No real data on screen | Camera fleet table | Source `recorded_izum` (DRAFT contract): the Tekel camera replays its real session, labelled RECORDED with date and time | fixed |
| A08 | forecast (TASK-303) | Tested on the toy network only | medium | Claim without evidence for Izmir | [Backtest on real IZUM counts](../../ai/reports/forecast_izum/REPORT.md) | Day-ahead peak counts: clearly better than the last count, no clear difference to the same weekday. The 15-min forecast cannot be tested on this data | fixed, with that limit |
| A09 | API | Rights per role | – | – | Every GET answers 401 without a login; every write answers 401 without a login and 403 for a viewer | none needed | checked |
| A10 | containers | Errors or tracebacks in the logs | – | – | None in backend, bridge, controllers, briefing, dashboard, fake camera; the broker warns that its password file is not owned by root | none needed | checked |

Not audited yet: Congestion, Before / after, Green wave and System performance tabs, every number against its source file, a fresh clone, and the proposal objectives 3.1–3.6 with TASK-301/302/303.
