"""Checks the planner in a real browser (Chromium, through Playwright).

    python tests/check_planner.py

It opens index.html from disk, so it needs no server and no network. Exits 1 on any failed check.
"""
import datetime as dt
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = ROOT / "index.html"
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


def main():
    source = PAGE.read_text(encoding="utf-8")
    emails = re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", source)
    check("the public copy carries no email address", not emails, emails[:3])
    check("no vh units (dvh, which Safari gets right)", not re.search(r"\d(?:\.\d+)?vh\b", source))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(PAGE.as_uri())
        page.wait_for_timeout(300)

        now = dt.date.today()
        blank = page.evaluate("""[document.getElementById('monthLabel').textContent.trim(), (document.querySelector('.day.today .n') || {}).textContent,
            document.querySelectorAll('.day.selected').length, document.querySelectorAll('.chip').length, document.querySelectorAll('#todoList li').length]""")
        check("it opens on this month, today marked and nothing expanded, blank: no events and no to-dos",
              blank == [now.strftime("%B %Y"), str(now.day), 0, 0, 0], blank)

        page.click("#nextBtn"); page.click("#todayBtn")
        shown = page.evaluate("[document.getElementById('monthLabel').textContent.trim(), (document.querySelector('.day.today .n') || {}).textContent]")
        check("from next month, Today comes back to this month, with today marked", shown == [now.strftime("%B %Y"), str(now.day)], shown)

        page.fill("#evTime", "14:00"); page.fill("#evEnd", "15:00")
        page.fill("#evTitle", "Check event"); page.click("#evColors .c-pink"); page.click("#evSubmit")
        page.wait_for_timeout(150)
        added = page.evaluate("""[[...document.querySelectorAll('#evList .name')].map(n => n.textContent),
            [...document.querySelectorAll('.day.today .chip .x')].map(x => x.textContent),
            document.querySelectorAll('#hours .blk').length]""")
        check("an event added in the day view shows in its list, on the month and on the timeline",
              added[0] == ["Check event"] and added[1] == ["Check event"] and added[2] == 1, added)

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

        check("no errors in the console", not errors, errors[:3])

        # between 900 and 1180px the sidebar spans the grades' row and the calendar's, and is the taller: its extra
        # height must not open a gap between the two
        gaps = []
        for w in (1180, 1000, 901):
            mid = browser.new_page(viewport={"width": w, "height": 900})
            mid.goto(PAGE.as_uri()); mid.wait_for_timeout(150)
            gaps.append(mid.evaluate("""Math.round(document.querySelector('.main').getBoundingClientRect().top
                - document.querySelector('.gradeside').getBoundingClientRect().bottom)"""))
            mid.close()
        check("at 1180, 1000 and 901 px the calendar sits one 20px gap under the grades", gaps == [20, 20, 20], gaps)
        browser.close()

    failed = results.count(False)
    print("%d passed, %d failed" % (len(results) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
