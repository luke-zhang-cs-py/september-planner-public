"""Records demo.gif: the planner driven in a real browser, with made-up sample entries.

    python tools/record_demo.py [page] [out.gif]

page defaults to the index.html beside this folder, out to demo.gif in the repo root. Needs
Playwright (with Chromium) and Pillow. The sample week is fictional and lives only in the
recording browser's own storage: nothing is written to the page or the repo but the GIF.
"""
import datetime as dt
import io
import json
import pathlib
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = pathlib.Path(sys.argv[1]).resolve().as_uri() if len(sys.argv) > 1 else (ROOT / "index.html").as_uri()
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "demo.gif"
VIEW = (1120, 760)      # under 1180px the grades card sits above the calendar, not in a column of its own
SCALE = 0.8             # the GIF is 896 x 608
GLIDE = 6               # frames for the pointer to travel to its next target
STEP_MS = 40


def sample_week(today):
    """A student's fortnight around today: classes, a match, a study group and a market. Fictional."""
    monday = today - dt.timedelta(days=today.weekday())
    day = lambda n: (monday + dt.timedelta(days=n)).isoformat()
    events = {}

    def add(n, time, end, title, kind, colour):
        events.setdefault(day(n), []).append({"id": "%s-%s" % (day(n), time), "time": time, "end": end, "title": title,
                                              "type": kind, "color": colour, "tz": "EST", "done": False})
    for week in (0, 7):
        add(week + 0, "10:00", "11:30", "Statistics lecture", "class", "green")
        add(week + 2, "10:00", "11:30", "Statistics lecture", "class", "green")
        add(week + 1, "13:00", "14:40", "Programming lab", "class", "amber")
        add(week + 3, "13:00", "14:40", "Programming lab", "class", "amber")
        add(week + 2, "18:00", "19:30", "Study group", "event", "violet")
        add(week + 4, "16:00", "17:00", "Five-a-side", "match", "blue")
        add(week + 5, "11:00", "12:00", "Farmers market", "personal", "orange")
    add(3, "15:30", "16:30", "Office hours", "event", "cyan")
    todos = [{"id": "t1", "text": "Problem set 6", "done": False},
             {"id": "t2", "text": "Email the TA about the lab", "done": False},
             {"id": "t3", "text": "Return library books", "done": True}]
    # a countdown set ten days ago to a date eighteen days ahead
    countdown = {"from": (today - dt.timedelta(days=10)).isoformat(), "to": (today + dt.timedelta(days=18)).isoformat()}
    return events, todos, countdown


def record(page_url=PAGE, out=OUT, today=None):
    today = today or dt.date.today()
    events, todos, countdown = sample_week(today)
    seed = "".join("localStorage.setItem(%s, %s);" % (json.dumps(k), json.dumps(json.dumps(v))) for k, v in (
        ("sept-planner.events.v1", events), ("sept-planner.todos.v1", todos), ("sept-planner.countdown.v1", countdown)))
    frames = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": VIEW[0], "height": VIEW[1]}, device_scale_factor=1)
        ctx.add_init_script(seed)
        page = ctx.new_page()
        page.goto(page_url)
        page.wait_for_timeout(500)
        # a pointer the viewer can follow (headless screenshots have none)
        page.evaluate("""() => { const c = document.createElement('div'); c.id = 'demoPointer';
            c.style.cssText = 'position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;'
              + 'border:2px solid #64242F;background:rgb(100 36 47 / 0.18);pointer-events:none;z-index:99;transition:transform .12s';
            document.body.appendChild(c); }""")
        at = [VIEW[0] * 0.6, VIEW[1] * 0.55]

        def snap(ms=STEP_MS):
            shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            frames.append((shot.resize((round(VIEW[0] * SCALE), round(VIEW[1] * SCALE)), Image.LANCZOS), ms))

        def point(x, y):
            page.evaluate("([x, y]) => { const c = document.getElementById('demoPointer'); c.style.left = x + 'px'; c.style.top = y + 'px'; }", [x, y])

        def glide_to(selector):
            box = page.locator(selector).first.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            for i in range(1, GLIDE + 1):
                t = i / GLIDE; e = t * t * (3 - 2 * t)
                point(at[0] + (x - at[0]) * e, at[1] + (y - at[1]) * e); snap()
            at[:] = [x, y]

        def click(selector, hold=STEP_MS):
            glide_to(selector)
            page.evaluate("() => document.getElementById('demoPointer').style.transform = 'scale(.7)'"); snap(80)
            page.locator(selector).first.click()
            page.evaluate("() => document.getElementById('demoPointer').style.transform = ''")
            page.wait_for_timeout(120); snap(hold)

        def type_in(selector, text):
            for ch in text:
                page.locator(selector).first.press_sequentially(ch); snap(55)

        def scroll_to(y, steps=8):
            start = page.evaluate("scrollY")
            for i in range(1, steps + 1):
                t = i / steps; e = t * t * (3 - 2 * t)
                page.evaluate("y => window.scrollTo({top: y, behavior: 'instant'})", start + (y - start) * e)
                snap()

        # It opens on this month, the sample fortnight on it. Hold that first frame: a page that shows this GIF in a
        # row that opens restarts it, so the first frame is what is seen first.
        point(*at); snap(1800)
        friday = (today - dt.timedelta(days=today.weekday()) + dt.timedelta(days=4)).day
        click(".day:not(.outside) >> text=/^%d$/" % friday, 500)
        scroll_to(page.evaluate("document.getElementById('dayView').getBoundingClientRect().top + scrollY - 16"))
        snap(900)
        # a new event: an afternoon coffee, in pink, between the lecture and the match
        page.fill("#evTime", "14:00"); page.fill("#evEnd", "15:00")
        page.select_option("#evType", "personal")
        swatches = Image.open(io.BytesIO(page.locator("#evColors").screenshot())).convert("RGB")
        click("#evTitle", 200)
        type_in("#evTitle", "Coffee with Sam")
        click("#evColors .c-pink", 300)
        click("#evSubmit", 1600)
        # money: a textbook logged in pounds, the term budget's totals moving
        scroll_to(0)
        click(".budsum", 700)
        click("#budAmt", 100)
        type_in("#budAmt", "24.99")
        click("#budWhat", 100)
        type_in("#budWhat", "Course textbook")
        click("#budForm button[type=submit]", 1800)
        click(".budsum", 500)
        # and a to-do ticked off
        click("#todoList input[type=checkbox]:not(:checked)", 1800)
        browser.close()

    first, rest = frames[0][0], [f for f, _ in frames[1:]]
    # one palette for every frame, drawn from frames across the whole recording so each scene's colours are in it, and
    # from the nine event colours blown up to a frame's size: as dots and strips they are too small to win a place
    picks = [frames[i][0] for i in range(0, len(frames), max(1, len(frames) // 8))]
    picks.append(swatches.resize(first.size, Image.NEAREST))
    sheet = Image.new("RGB", (first.width, first.height * len(picks)))
    for i, im in enumerate(picks):
        sheet.paste(im, (0, i * first.height))
    palette = sheet.quantize(colors=192, method=Image.Quantize.MEDIANCUT)
    quant = lambda im: im.quantize(palette=palette, dither=Image.Dither.NONE)
    quant(first).save(out, save_all=True, append_images=[quant(f) for f in rest], duration=[ms for _, ms in frames],
                      loop=0, optimize=True, disposal=1)
    return len(frames), sum(ms for _, ms in frames)


if __name__ == "__main__":
    n, ms = record()
    print("%s: %d frames, %.1f s, %.2f MB" % (OUT.name, n, ms / 1000, OUT.stat().st_size / 1e6))
