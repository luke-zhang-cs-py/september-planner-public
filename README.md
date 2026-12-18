# September Planner

[![checks](https://github.com/luke-zhang-cs-py/september-planner-public/actions/workflows/checks.yml/badge.svg)](https://github.com/luke-zhang-cs-py/september-planner-public/actions/workflows/checks.yml)

A semester planner in one HTML file: a month calendar with a timeline for each day, to-do lists, a term budget in
pounds and Canadian dollars, a free-slot finder and reminders. It starts empty, and what you add stays in your browser.

### ▶ [Open the planner →](https://luke-zhang-cs-py.github.io/september-planner-public/)

![The planner on a light warm-grey page: it opens on September 2026, then Today jumps to this month and a made-up student fortnight of lectures, labs, a study group and a five-a-side, each in its own colour. Friday's day view gets a 2 PM coffee, typed in and marked pink, which appears in the list and on the timeline; the term budget opens and a £24.99 textbook is logged, taking it from £500.00 to £475.01 with the Canadian-dollar cost beside it; then a to-do is ticked off](demo.gif)

*Above: the planner with a made-up fortnight, recorded by [`tools/record_demo.py`](tools/record_demo.py). The sample
entries live only in the recording browser.*

## What it does

- **Calendar and day view.** Click a day for its events, its own to-dos and a timeline from 5 AM to 10 PM. Events are
  classes, matches, personal or general, each in one of **9** colours.
- **Term budget.** Log what you spend in pounds, or the Canadian dollars a card actually charged. Totals show in both,
  at the ECB reference rate plus the card's 2.5% markup. The rates are editable, because the page fetches nothing.
- **Free slots.** Today's open slots of a chosen length between two times, with clashes struck through.
- **Reminders.** A browser notification 30 minutes before an event, or an email covering the next 30 minutes, sent from
  your own mail client.
- **Backup and sync.** Export and import a JSON backup. A sync link keeps two devices in step through one Firebase
  database, the only connection the page's Content-Security-Policy allows.

## How it's built

**1** HTML file, **0** dependencies and no build step: plain HTML, CSS and JavaScript. Its template is the planner in
[Almanac](https://github.com/luke-zhang-cs-py/Almanac-Main-Full-Stack-Calendar) (`standalone/planner/`).

The look is a light warm-grey page (`#DFD9D8`) with deep wine controls (`#64242F`) and a brick accent (`#B44446`).
Every shade made from them is set in OKLCH, the borders are the ink at a low alpha so they read the same on every
surface, and the **9** event colours share one OKLCH lightness, so each holds **3:1** on the day boxes.

[`tests/check_planner.py`](tests/check_planner.py) runs 9 checks in a real browser on every push. It checks that the
page opens blank, that Today, adding an event and logging a purchase work, the contrast of every text and event
colour, and that there are no console errors.

```
pip install playwright && python -m playwright install chromium
python tests/check_planner.py
```

MIT licensed.
