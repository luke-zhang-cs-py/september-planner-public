"""Checks the planner in a real browser (Chromium, through Playwright).

    python tests/check_planner.py

It opens index.html from disk, so it needs no server and no network. Each page opens at a fixed moment, its clock
paused there, with the device set to a zone other than Boston's. Exits 1 on any failed check.
"""
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = ROOT / "index.html"
CLOCK_LEAD_IN = dt.timedelta(minutes=1)
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail == "" else "  [%s]" % (detail,)))


# Contrast, read off the rendered page: each colour drawn on a 1x1 canvas and read back as sRGB, any alpha laid over
# the ground beneath it, then the WCAG ratio.
CONTRAST = r"""
() => {
  const c = document.createElement('canvas'); c.width = c.height = 1;
  const g = c.getContext('2d', {willReadFrequently: true});
  const probe = document.createElement('i'); document.body.appendChild(probe);
  const rgba = expr => { probe.style.color = expr; g.clearRect(0, 0, 1, 1); g.fillStyle = getComputedStyle(probe).color;
    g.fillRect(0, 0, 1, 1); return [...g.getImageData(0, 0, 1, 1).data]; };
  const over = (fg, bg) => [0, 1, 2].map(i => fg[i] * fg[3] / 255 + bg[i] * (1 - fg[3] / 255));
  const lum = p => p.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); })
                    .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const bg = rgba('var(--bg)').slice(0, 3);
  const ground = n => over(rgba('var(' + n + ')'), bg);
  const grounds = {'--bg': bg, '--surface': ground('--surface'), '--surface-2': ground('--surface-2'),
                   '--past': ground('--past'), '--accent-soft': ground('--accent-soft')};
  const text = [], marks = [];
  for (const fg of ['--text', '--text-dim', '--text-faint', '--accent-ink', '--danger'])
    for (const [n, gp] of Object.entries(grounds)) text.push([fg, n, ratio(over(rgba('var(' + fg + ')'), gp), gp)]);
  text.push(['--surface-2', '--accent-ink', ratio(grounds['--surface-2'], over(rgba('var(--accent-ink)'), bg))]);
  for (const k of ['cyan', 'amber', 'violet', 'green', 'pink', 'blue', 'orange', 'slate', 'red']) {
    const el = document.createElement('span'); el.className = 'c-' + k; document.body.appendChild(el);
    marks.push(['c-' + k, ratio(over(rgba(getComputedStyle(el).backgroundColor), grounds['--surface-2']), grounds['--surface-2'])]); el.remove();
  }
  probe.remove();
  return {text, marks};
}
"""


def open_page(browser, instant, zone, viewport=(1280, 900), store=None, init=None):
    """A page at a fixed moment (the clock paused there), the device in zone, with localStorage seeded on the first
    load only, so a reload finds what the page itself saved, and init run before the page's own script on every
    load. Returns (context, page, errors)."""
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, timezone_id=zone)
    if store:
        sets = "".join("localStorage.setItem(%s, %s);" % (json.dumps(k), json.dumps(json.dumps(v))) for k, v in store.items())
        ctx.add_init_script("if (!sessionStorage.getItem('seeded')) { %s sessionStorage.setItem('seeded', '1'); }" % sets)
    if init:
        ctx.add_init_script(init)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    # install() starts the clock running, so pausing at the very instant it was installed at races the real time in
    # between ("Cannot fast-forward to the past"). Installed a minute early, it is paused at the moment itself,
    # before the page loads and sets any timer.
    at = dt.datetime.fromisoformat(instant)
    page.clock.install(time=at - CLOCK_LEAD_IN)
    page.clock.pause_at(at)
    page.goto(PAGE.as_uri())
    page.wait_for_timeout(100)
    return ctx, page, errors


def events_of(page):
    return page.evaluate("JSON.parse(localStorage.getItem('sept-planner.events.v1') || '{}')")


TODAY = "[document.getElementById('monthLabel').textContent.trim(), (document.querySelector('.day.today .n') || {}).textContent]"
COUNTDOWN = "[cdNum.textContent, cdLabel.textContent, cdSub.textContent, cdBar.style.width, cdOpen.hidden]"
# markup in a field that ends up in a class name; the page's CSP blocks the image, and the error runs the handler
HOSTILE = 'x"><img src=x onerror="window.__pwned=1">'


def check_untrusted(browser, errors):
    """What comes from storage, a backup or a sync link is data, never markup, and a malformed row is left out
    rather than stopping the page from drawing."""
    day = [{"id": "ok", "time": "10:00", "end": "11:00", "title": "Kept", "type": "class", "tz": "EST", "done": False},
           {"id": "painted", "time": "12:00", "end": "13:00", "title": "Painted", "type": "event", "color": HOSTILE,
            "tz": "EST", "done": False},
           {"id": "typed", "time": "13:00", "end": "14:00", "title": "Typed", "type": HOSTILE, "tz": "EST", "done": False},
           {"id": "no-time", "title": "No time", "type": "event"}, {"id": "odd-end", "time": "15:00", "end": 16},
           None, "junk"]
    store = {"sept-planner.events.v1": {"2026-12-17": day, "2026-12-18": "not a list"}, "sept-planner.est.v1": True,
             "sept-planner.countdown.v1": {"from": "2026-12-10", "to": "2026-12-24"},
             "sept-planner.todos.v1": [None, 5, {"id": "t", "text": "Kept to-do", "done": False}],
             "sept-planner.daytodos.v1": {"2026-12-17": [None, {"id": "d", "text": "Kept day task", "done": False}]}}
    ctx, page, errs = open_page(browser, "2026-12-17T17:00:00Z", "Europe/London", store=store)
    page.click("#todayBtn")
    page.keyboard.press("c")                   # the countdown's boxes draw each event's colour too
    page.wait_for_timeout(150)
    ran = page.evaluate("[!!window.__pwned, document.querySelectorAll('img').length]")
    check("a colour or type that carries markup stays inside its class name: nothing injected, nothing run (the "
          "month, the day's list and timeline, the countdown's boxes)", ran == [False, 0], ran)
    shown = page.evaluate("""[[...document.querySelectorAll('.day.today .chip .x')].map(x => x.textContent),
        [...document.querySelectorAll('#todoList .txt')].map(x => x.textContent),
        [...document.querySelectorAll('#dtList .txt')].map(x => x.textContent)]""")
    check("malformed rows in storage are left out, not fatal: the day's good events, the to-do and the day's task "
          "still show, with no error", shown == [["Kept", "Painted", "Typed"], ["Kept to-do"], ["Kept day task"]]
          and not errs, (shown, errs[:2]))
    errors += errs; ctx.close()


def import_backup(page, backup):
    """Imports backup through the page's own file picker, accepting its confirm."""
    page.once("dialog", lambda d: d.accept())
    page.set_input_files("#importFile", files=[{"name": "backup.json", "mimeType": "application/json",
                                               "buffer": json.dumps(backup).encode()}])
    page.wait_for_timeout(300)


def check_import(browser, errors):
    ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London")
    import_backup(page, {"app": "september-planner", "version": 1, "exportedAt": 20261217,
                         "events": {"2026-12-17": [{"id": "e", "time": "10:00", "end": "11:00", "title": "Imported event",
                                                    "type": "class", "tz": "EST", "done": False}, None]},
                         "todos": [{"id": "t", "text": "Imported to-do", "done": False}, "junk"]})
    got = [page.text_content("#dataMsg"), page.evaluate("[...document.querySelectorAll('.day.today .chip .x')].map(x => x.textContent)")]
    check("a backup with a malformed row and a numeric date imports its good rows and says how many",
          got == ["Imported 2 items.", ["Imported event"]] and not errs, (got, errs[:2]))
    errors += errs; ctx.close()


TAKEN = "[...document.querySelectorAll('#slotGrid .slot.taken')].map(s => s.textContent.trim())"


def check_slots(browser, errors):
    """Free slots are redrawn whenever the events change, and an event lasts as long as it does on the timeline."""
    ctx, page, errs = open_page(browser, "2026-12-17T14:00:00Z", "Asia/Tokyo")      # 09:00 in Boston
    import_backup(page, {"app": "september-planner", "version": 1, "exportedAt": "2026-12-17T14:00:00.000Z",
                         "events": {"2026-12-17": [{"id": "m", "time": "15:00", "title": "Five-a-side", "type": "match",
                                                    "tz": "EST", "done": False}]}})
    after_import = page.evaluate(TAKEN)
    page.click("#todayBtn")
    page.fill("#evTime", "11:00"); page.fill("#evEnd", "12:00"); page.fill("#evTitle", "Seminar"); page.click("#evSubmit")
    page.wait_for_timeout(100)
    after_add = page.evaluate(TAKEN)
    check("the free slots are redrawn after an import, where a match with no end blocks 15:00 and 16:00 as on the "
          "timeline, and after an event is added", (after_import, after_add) == (["15:00", "16:00"], ["11:00", "15:00", "16:00"]),
          (after_import, after_add))
    page.fill("#slotFrom", ""); page.click("#slotForm button[type=submit]")
    kept = [page.evaluate("localStorage.getItem('sept-planner.hours.v1')"), page.text_content("#slotNote")]
    check("Set hours with a time emptied changes nothing", kept[0] is None and "between 09:00 and 17:00" in kept[1], kept)
    errors += errs; ctx.close()


def check_budget_over(browser, errors):
    budget = {"limitMinor": 1000, "rates": {"cad": "1.6064", "gbp": "0.85815", "on": "2026-09-11"},
              "spends": [{"id": "s", "on": "2026-12-17", "loggedOn": "2026-12-17", "what": "Boots", "pence": 1500}]}
    ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London", store={"sept-planner.budget.v1": budget})
    left, chip = page.text_content("#budLeft"), page.text_content("#budChip")
    check("over budget, the top bar's chip says so once, as the budget card does",
          left == "£5.00 over" and chip.startswith("£5.00 over · CA$") and chip.count("over") == 1, (left, chip))
    errors += errs; ctx.close()


def check_export(browser, errors):
    """A backup holds what the planner holds, in the shape Almanac reads, named for Boston's date."""
    ev = {"id": "e", "time": "10:00", "end": "11:00", "title": "Lecture", "type": "class", "tz": "EST", "done": False}
    store = {"sept-planner.events.v1": {"2026-12-18": [ev]}, "sept-planner.est.v1": True,
             "sept-planner.todos.v1": [{"id": "t", "text": "Read", "done": True}],
             "sept-planner.daytodos.v1": {"2026-12-18": [{"id": "d", "text": "Print notes", "done": False}]}}
    ctx, page, errs = open_page(browser, "2026-12-18T03:30:00Z", "Europe/London", store=store)   # 22:30 on the 17th
    with page.expect_download() as got:
        page.click("#exportBtn")
    backup = json.loads(pathlib.Path(got.value.path()).read_text(encoding="utf-8"))
    want = {"app": "september-planner", "version": 1, "exportedAt": "2026-12-18T03:30:00.000Z", "reminderEmail": "",
            "reminderLeadMinutes": 30, "events": store["sept-planner.events.v1"],
            "dayTodos": store["sept-planner.daytodos.v1"], "todos": store["sept-planner.todos.v1"]}
    check("Export backup writes every event and to-do, with the reminder settings, to planner-backup-<Boston's date>.json",
          backup == want and list(backup) == list(want) and got.value.suggested_filename == "planner-backup-2026-12-17.json",
          (got.value.suggested_filename, backup))
    errors += errs; ctx.close()


# A browser notification that only records itself, with permission already given
NOTIFY = """window.__shown = [];
window.Notification = function(title, opts){ window.__shown.push([title, opts.body]); };
Notification.permission = "granted";
Notification.requestPermission = function(){ return Promise.resolve("granted"); };"""


def check_notifications(browser, errors):
    """With reminders on, an event starting within 30 minutes is announced once, and not again after a reload."""
    day = [{"id": "a", "time": "15:00", "end": "16:00", "title": "Seminar", "type": "class", "tz": "EST", "done": False},
           {"id": "b", "time": "15:10", "end": "15:40", "title": "Crossed out", "type": "event", "tz": "EST", "done": True},
           {"id": "c", "time": "15:20", "end": "16:00", "title": "Later", "type": "event", "tz": "EST", "done": False}]
    store = {"sept-planner.events.v1": {"2026-12-17": day}, "sept-planner.est.v1": True, "sept-planner.notify.v1": {"on": True}}
    ctx, page, errs = open_page(browser, "2026-12-17T19:45:00Z", "Asia/Tokyo", store=store, init=NOTIFY)   # 14:45 EST
    first = page.evaluate("window.__shown")
    page.reload(); page.wait_for_timeout(100)
    again = page.evaluate("window.__shown")
    check("with reminders on, the 15:00 seminar is announced at 14:45 (not the crossed-out one, nor the 15:20), and "
          "not again after a reload", first == [["Seminar", "In 15 minutes · 3:00 PM – 4:00 PM EST"]] and again == [],
          (first, again))
    errors += errs; ctx.close()


def check_no_courses(browser, errors):
    ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London")
    overall = page.text_content("#gOverall").strip()
    check("with no courses, the grades card says so rather than 'every course withdrawn'", overall == "no courses", overall)
    errors += errs; ctx.close()


def check_sync_link(browser, errors):
    """The sync link is the only key to a synced planner, so its id comes from the browser's CSPRNG. Nothing leaves
    the machine: every request to the sync database is answered here."""
    ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London")
    calls = []

    def answer(route):
        calls.append(route.request.method)
        if route.request.resource_type == "eventsource":
            route.fulfill(status=204)          # no stream: the listener closes without retrying
        else:
            route.fulfill(status=200, content_type="application/json", body="null")
    ctx.route(re.compile(r"^https?://"), answer)
    page.evaluate("Math.random = () => 0.5")   # with the clock paused as well, an id made from the two would repeat
    page.click("#syncBtn")
    first = page.input_value("#syncLink")
    page.once("dialog", lambda d: d.accept())
    page.click("#syncBtn")
    page.wait_for_timeout(100)
    second = page.input_value("#syncLink")
    ids = [(re.search(r"[?&]sync=([A-Za-z0-9]+)$", u) or [None, ""])[1] for u in (first, second)]
    check("each new sync link gets a fresh 128-bit id from crypto.getRandomValues, even with Math.random and the clock "
          "fixed", ids[0] != ids[1] and all(re.fullmatch(r"[0-9a-f]{32}", i) for i in ids) and "PUT" in calls,
          (ids, calls))
    errors += errs; ctx.close()


def main():
    source = PAGE.read_text(encoding="utf-8")
    emails = re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", source)
    check("the public copy carries no email address", not emails, emails[:3])
    check("no vh units (dvh, which Safari gets right)", not re.search(r"\d(?:\.\d+)?vh\b", source))
    errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        # 03:30 UTC on 18 December: 22:30 on the 17th in Boston, already the 18th on a device in London
        ctx, page, errs = open_page(browser, "2026-12-18T03:30:00Z", "Europe/London")
        blank = page.evaluate("""[document.getElementById('monthLabel').textContent.trim(), (document.querySelector('.day.today .n') || {}).textContent,
            document.querySelectorAll('.day.selected').length, document.querySelectorAll('.chip').length, document.querySelectorAll('#todoList li').length]""")
        check("it opens on Boston's today, 17 December (the device, in London, is on the 18th): today marked, nothing "
              "expanded, blank", blank == ["December 2026", "17", 0, 0, 0], blank)

        page.click("#nextBtn"); page.click("#todayBtn")
        check("from next month, Today comes back to this month, with today marked", page.evaluate(TODAY) == ["December 2026", "17"], page.evaluate(TODAY))

        page.fill("#evTime", "14:00"); page.fill("#evEnd", "15:00")
        page.fill("#evTitle", "Check event"); page.click("#evColors .c-pink"); page.click("#evSubmit")
        page.wait_for_timeout(150)
        added = page.evaluate("""[[...document.querySelectorAll('#evList .name')].map(n => n.textContent),
            [...document.querySelectorAll('.day.today .chip .x')].map(x => x.textContent),
            document.querySelectorAll('#hours .blk').length, document.getElementById('evList').textContent]""")
        check("an event added in the day view shows in its list, on the month and on the timeline, in EST by default",
              added[:3] == [["Check event"], ["Check event"], 1] and "2:00 PM" in added[3] and "EST" in added[3], added)

        page.click(".budsum")
        before = page.text_content("#budLeft")
        page.fill("#budAmt", "24.99"); page.fill("#budWhat", "Textbook"); page.click("#budForm button[type=submit]")
        page.wait_for_timeout(150)
        after = [page.text_content("#budLeft"), page.text_content("#budLeftCad"), page.text_content("#budList")]
        check("a purchase logged in pounds comes off the term budget, with its Canadian-dollar cost beside it",
              (before, after[0]) == ("£500.00", "£475.01") and "CA$" in after[1] and "Textbook" in after[2], (before, after))

        c = page.evaluate(CONTRAST)
        # `not r >= x` rather than `r < x`: a ratio that came out NaN is a failure, not a pass
        weak = [(f, g, r) for f, g, r in c["text"] if not (r or 0) >= 4.5]
        check("every text colour holds 4.5:1 on every ground it sits on (%d pairs)" % len(c["text"]), not weak, weak)
        faint = [(k, r) for k, r in c["marks"] if not (r or 0) >= 3]
        check("each of the 9 event colours holds 3:1 on the day boxes", len(c["marks"]) == 9 and not faint, faint)
        errors += errs; ctx.close()

        # Tokyo's New Year's Day is still 31 December in Boston
        ctx, page, errs = open_page(browser, "2027-01-01T04:30:00Z", "Asia/Tokyo")
        check("on a device in Tokyo already in 2027, it is still 31 December 2026: Boston's date", page.evaluate(TODAY) == ["December 2026", "31"], page.evaluate(TODAY))
        errors += errs; ctx.close()

        # free slots from Boston's time now: 14:20 EST, hours 09:00-17:00 by the hour
        ctx, page, errs = open_page(browser, "2026-12-17T19:20:00Z", "Asia/Tokyo")
        slots = page.evaluate("[...document.querySelectorAll('#slotGrid .slot:not(.taken)')].map(s => s.textContent.trim().slice(0, 5))")
        check("today's free slots start after 14:20 in Boston, whatever the device's time", slots == ["15:00", "16:00"], slots)
        errors += errs; ctx.close()

        # once: upcoming GMT and BST events become the same moments in Boston, marked EST; earlier ones stay
        seeded = {"2026-12-01": [{"id": "past", "time": "10:00", "end": "11:00", "title": "Past", "type": "event", "tz": "BST", "done": False}],
                  "2026-12-20": [{"id": "bst", "time": "14:00", "end": "15:00", "title": "Lunch", "type": "event", "tz": "BST", "done": False}],
                  "2026-12-21": [{"id": "gmt", "time": "03:00", "end": "04:00", "title": "Early", "type": "event", "tz": "GMT", "done": False}],
                  "2027-07-01": [{"id": "summer", "time": "14:00", "end": "15:00", "title": "Summer", "type": "event", "tz": "BST", "done": False}],
                  "2026-12-22": [{"id": "odd", "time": "noon", "title": "Unreadable", "type": "event", "tz": "GMT", "done": False}]}
        ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Asia/Tokyo", store={"sept-planner.events.v1": seeded})
        ev = events_of(page)
        flat = {x["id"]: [d, x.get("time"), x.get("end"), x.get("tz")] for d, xs in ev.items() for x in xs}
        want = {"past": ["2026-12-01", "10:00", "11:00", "BST"],     # before today: as it happened
                "bst": ["2026-12-20", "08:00", "09:00", "EST"],      # 14:00 BST is 13:00 UTC, 08:00 in Boston
                "gmt": ["2026-12-20", "22:00", "23:00", "EST"],      # 03:00 GMT is 22:00 the evening before in Boston
                "summer": ["2027-07-01", "09:00", "10:00", "EST"],   # 13:00 UTC is 09:00 under daylight saving
                "odd": ["2026-12-22", "noon", None, "GMT"]}          # a time it can't read is left alone
        page.reload(); page.wait_for_timeout(100)
        check("upcoming GMT and BST events become the same moments in Boston, marked EST, once; earlier and unreadable ones stay",
              flat == want and events_of(page) == ev, {k: (flat.get(k), want[k]) for k in want if flat.get(k) != want[k]} or "changed on reload")
        errors += errs; ctx.close()

        # the next-30-minutes email at 14:45 in Boston: an EST event at 15:00, and a GMT one at 20:10, which is 15:10
        soon = {"2026-12-17": [{"id": "a", "time": "15:00", "end": "16:00", "title": "Seminar", "type": "class", "tz": "EST", "done": False},
                               {"id": "b", "time": "20:10", "end": "21:00", "title": "Call home", "type": "personal", "tz": "GMT", "done": False},
                               {"id": "c", "time": "16:00", "end": "17:00", "title": "Later", "type": "event", "tz": "EST", "done": False}]}
        ctx, page, errs = open_page(browser, "2026-12-17T19:45:00Z", "Asia/Tokyo", store={"sept-planner.events.v1": soon, "sept-planner.est.v1": True})
        page.hover("#emailBtn"); page.focus("#emailBtn")
        mail = urllib.parse.unquote(page.get_attribute("#emailBtn", "href") or "")
        check("reminders time each event on its own zone's clock: at 14:45 EST the next 30 minutes hold the 15:00 EST "
              "seminar and the 20:10 GMT call, not the 16:00", "3:00 PM Seminar (+1 more)" in mail and "Call home" in mail and "Later" not in mail, mail[:200])
        errors += errs; ctx.close()

        # the countdown: none until set; days left to the date set; kept; cleared
        ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London")
        none = page.evaluate(COUNTDOWN)
        page.keyboard.press("c")
        check("the countdown starts with no date, and no All countdowns to open", none[:2] == ["–", "no date set"] and none[4] and page.evaluate("cdOverlay.hidden"), none)
        page.fill("#cdTo", "2026-12-27"); page.click("#cdSet")
        set_ = page.evaluate(COUNTDOWN)
        page.clock.pause_at("2026-12-20T15:00:00Z"); page.reload(); page.wait_for_timeout(100)
        later = page.evaluate(COUNTDOWN)
        check("set to 27 December on the 17th it reads 10 days, 0 of 10 elapsed; three days on, after a reload, 7 and 3 of 10",
              set_[:4] == ["10", "days remaining", "0 of 10 elapsed · ends Dec 27, 2026", "0%"] and not set_[4]
              and later[:4] == ["7", "days remaining", "3 of 10 elapsed · ends Dec 27, 2026", "30%"], (set_, later))
        page.fill("#cdTo", ""); page.click("#cdSet")
        check("emptying the date clears the countdown", page.evaluate("[cdLabel.textContent, localStorage.getItem('sept-planner.countdown.v1')]") == ["no date set", None])
        errors += errs; ctx.close()

        ctx, page, errs = open_page(browser, "2026-12-17T15:00:00Z", "Europe/London", store={"sept-planner.countdown.v1": {"from": "2026-12-20", "to": "2026-12-10"}})
        check("a stored countdown that ends before it starts reads as none", page.evaluate("cdLabel.textContent") == "no date set")
        errors += errs; ctx.close()

        check_untrusted(browser, errors)
        check_import(browser, errors)
        check_sync_link(browser, errors)
        check_slots(browser, errors)
        check_budget_over(browser, errors)
        check_no_courses(browser, errors)
        check_export(browser, errors)
        check_notifications(browser, errors)

        check("no errors in the console, on any of those pages", not errors, errors[:3])

        # between 900 and 1180px the sidebar spans the grades' row and the calendar's, and is the taller: its extra
        # height must not open a gap between the two
        gaps = []
        for w in (1180, 1000, 901):
            ctx, mid, _ = open_page(browser, "2026-12-17T15:00:00Z", "America/New_York", viewport=(w, 900))
            gaps.append(mid.evaluate("""Math.round(document.querySelector('.main').getBoundingClientRect().top
                - document.querySelector('.gradeside').getBoundingClientRect().bottom)"""))
            ctx.close()
        check("at 1180, 1000 and 901 px the calendar sits one 20px gap under the grades", gaps == [20, 20, 20], gaps)
        browser.close()

    failed = results.count(False)
    print("%d passed, %d failed" % (len(results) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
