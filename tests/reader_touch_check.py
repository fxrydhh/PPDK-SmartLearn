"""Run with Playwright and local Chrome. Speech is captured instead of played."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
reader = (root / "templates/_reader.html").read_text(encoding="utf-8")
toolbar = reader[reader.index("<nav"):reader.index("<details")]

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(has_touch=True, is_mobile=True, viewport={"width":390, "height":800})
    page.on("pageerror", lambda error: print(error))
    page.set_content(f"""
        <meta name="viewport" content="width=device-width">
        <body class="settings">{toolbar}<details id="shortcuts"><button id="read-shortcuts"></button></details>
        <p>First sentence</p><button class="choice-card" aria-label="Three" onclick="window.submitted=true">3</button>
        <a href="#destination">Home</a>
        <label>Music<input type="checkbox"></label>
        <script>window.spoken = []; speechSynthesis.speak = u => spoken.push(u.text);</script>
    """)
    page.add_style_tag(path=root / "static/access/page.css")
    page.add_script_tag(path=root / "static/accessibility.js")
    page.evaluate("PageReader.configure({speech_enabled:1,hover_reading:1,volume:75,speech_rate:1})")
    client = page.context.new_cdp_session(page)

    def gesture(selector, distance=0):
        box = page.locator(selector).bounding_box()
        point = dict(x=box["x"] + 8, y=box["y"] + box["height"]/2)
        if distance < 0:
            point["x"] -= distance
        client.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[point]))
        if distance:
            point["x"] += distance
            client.send("Input.dispatchTouchEvent", dict(type="touchMove", touchPoints=[point]))
        else:
            page.wait_for_timeout(650)
        client.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
        page.wait_for_timeout(100)

    def check(expected):
        spoken = page.evaluate("spoken")
        assert spoken and expected in spoken[-1], spoken

    page.tap("#reader-hint")
    check("Swipe right")
    page.tap("p")
    check("First sentence")
    gesture(".choice-card", 90)
    check("Three")
    gesture("p", 90)
    check("Home")
    gesture("p", -90)
    check("Three")
    for selector, text in [(".choice-card", "Three"), ("a", "Home"), ("label", "Music, off")]:
        gesture(selector)
        check(text)
    assert not page.evaluate("window.submitted || location.hash || document.querySelector('input').checked")
    page.tap(".choice-card")
    assert page.evaluate("window.submitted")
    page.evaluate("document.body.style.minHeight = '2000px'")
    before = page.evaluate("spoken.length")
    for event, y in [("touchStart", 650), ("touchMove", 500), ("touchMove", 350), ("touchEnd", None)]:
        client.send("Input.dispatchTouchEvent", dict(type=event, touchPoints=[dict(x=170, y=y)] if y else []))
    page.wait_for_timeout(150)
    assert page.evaluate("scrollY") > 0
    assert page.evaluate("spoken.length") == before
    browser.close()
