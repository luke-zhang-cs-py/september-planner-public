# September Planner

[![checks](https://github.com/luke-zhang-cs-py/september-planner-public/actions/workflows/checks.yml/badge.svg)](https://github.com/luke-zhang-cs-py/september-planner-public/actions/workflows/checks.yml)

A semester planner in one HTML file: a month calendar with a timeline for each day, to-do lists, a term budget in
pounds and Canadian dollars, a free-slot finder, reminders and a countdown, all on Eastern time. It starts empty, and
what you add stays in your browser.

### ▶ [Open the planner →](https://luke-zhang-cs-py.github.io/september-planner-public/)

![The planner on a light warm-grey page, on this month with a made-up student fortnight of lectures, labs, a study group and a five-a-side, each in its own colour, and a countdown with 18 days to go. Friday's day view gets a 2 PM coffee, typed in and marked pink, which appears in the list and on the timeline; the term budget opens and a £24.99 textbook is logged, taking it from £500.00 to £475.01 with the Canadian-dollar cost beside it; then a to-do is ticked off](demo.gif)

*Above: the planner with a made-up fortnight, recorded by [`tools/record_demo.py`](tools/record_demo.py). The sample
entries live only in the recording browser.*

## What it does

- **Calendar and day view.** Click a day for its events, its own to-dos and a timeline from 5 AM to 10 PM. Events are
  classes, matches, personal or general, each in one of **9** colours.
- **Eastern time.** The planner keeps Boston's clock whatever zone the device is in: what today is, the time now, and
  when an event starts. New events are EST, the name it gives Boston's clock all year, EDT included. GMT and BST are
  still there for an event on UK time, and its reminder comes at the right moment.
- **Term budget.** Log what you spend in pounds, or the Canadian dollars a card actually charged. Totals show in both,
  at the ECB reference rate plus the card's 2.5% markup. The rates are editable, because the page fetches nothing.
- **Free slots.** Open slots of a chosen length between two times, today's or the open day's, with clashes struck
  through and kept in step as events change.
- **Reminders.** A browser notification 30 minutes before an event, or an email covering the next 30 minutes, sent from
  your own mail client.
- **Countdown.** Days left to a date you set, with a box for each day of it showing what's on.
- **Backup and sync.** Export and import a JSON backup. A sync link keeps two devices in step through one Firebase
  database, the only connection the page's Content-Security-Policy allows.

## How it's built

**1** HTML file, **0** dependencies and no build step: plain HTML, CSS and JavaScript. Its template is the planner in
[Almanac](https://github.com/luke-zhang-cs-py/Almanac-Main-Full-Stack-Calendar) (`standalone/planner/`).

The look is a light warm-grey page (`#DFD9D8`) with deep wine controls (`#64242F`) and a brick accent (`#B44446`).
Every shade made from them is set in OKLCH, the borders are the ink at a low alpha so they read the same on every
surface, and the **9** event colours share one OKLCH lightness, so each holds **3:1** on the day boxes.

[`tests/check_planner.py`](tests/check_planner.py) runs 28 checks in a real browser on every push, each page at a
fixed moment with the device in a zone other than Boston's. They cover the page opening blank on Boston's today, Today,
adding an event and logging a purchase, free slots and reminders on the right clock, moving GMT and BST events saved by
an earlier version to Eastern, the countdown, the contrast of every text and event colour, the layout at mid widths,
rows from storage or a backup read as data (never markup, and a malformed one left out), a fresh random id for each
sync link (with every request answered locally), free slots kept in step with the events, the backup file, a
reminder shown once, and no console errors.

```
pip install playwright && python -m playwright install chromium
python tests/check_planner.py
```

MIT licensed.
