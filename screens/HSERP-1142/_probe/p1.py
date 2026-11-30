import sys, os, re, json
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "common"))
from tms_auth import auto_login, resolve_creds
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
BASE = "https://d36zje9iki0bfb.cloudfront.net"
acct = sys.argv[1] if len(sys.argv) > 1 else "HOANGNHAT"
path = sys.argv[2] if len(sys.argv) > 2 else "/my-task"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidence")
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
    p = ctx.new_page(); p.set_default_timeout(8000)
    p.goto(BASE + "/my-task", wait_until="domcontentloaded")
    auto_login(p, resolve_creds(False, acct))
    p.wait_for_timeout(4000)
    print("url", p.url)
    links = p.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => (a.innerText||'').trim().replace(/\\n/g,' ')+' -> '+a.getAttribute('href'))")
    print("LINKS:", links)
    btns = p.evaluate("() => [...document.querySelectorAll('aside button, nav button')].map(a => (a.innerText||'').trim())")
    print("BTN:", btns)
    if path != "/my-task":
        p.goto(BASE + path, wait_until="domcontentloaded")
        p.wait_for_timeout(3500)
        print("url2", p.url)
        print("BODY:", p.inner_text("body")[:3000])
        p.screenshot(path=os.path.join(OUT, "probe_" + acct + "_" + re.sub(r"\W", "_", path) + ".png"), full_page=True)
    b.close()
