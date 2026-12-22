"""End-to-end UI smoke test: signs in as every demo user and opens every screen.

Fails on: JavaScript errors, failed /api calls (4xx/5xx other than expected FORBIDDEN),
and visible 'undefined' / 'NaN' / '[object Object]' text.

Usage:  python3 tests/e2e_ui.py http://localhost:8787
        python3 tests/e2e_ui.py https://<your-published-address>
"""
import sys, re, json
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8787').rstrip('/')
APP = BASE + '/tables-erp.html'
USERS = [('admin', 'admin123'), ('raghda', 'raghda123'), ('shereen', 'shereen123'), ('aliaa', 'aliaa123'), ('eventmanager', 'event123'),
         ('eventmanager2', 'event123'), ('designer', 'designer123'), ('keeper', 'keeper123'),
         ('warehouse', 'warehouse123'), ('nour', 'nour123')]
ROUTES = ['dashboard', 'pipeline', 'approvals', 'events', 'lookbook', 'customers', 'quotations', 'design', 'production',
          'resources', 'warehouse', 'checkout', 'logistics', 'finance', 'payroll', 'analytics', 'archive', 'settings', 'leads', 'calendar']
BAD_TEXT = re.compile(r'\bundefined\b|\bNaN\b|\[object Object\]')

problems = []
visited = 0

def run():
    global visited
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        for user, pw in USERS:
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            page = ctx.new_page()
            errs = []
            page.on('pageerror', lambda e, u=user: errs.append(f'[{u}] JS error: {e}'))
            page.on('console', lambda m, u=user: errs.append(f'[{u}] console.error: {m.text}') if m.type == 'error' else None)
            page.on('response', lambda r, u=user: errs.append(f'[{u}] HTTP {r.status} {r.request.method} {r.url}') if '/api/' in r.url and r.status >= 400 else None)
            page.goto(APP, wait_until='networkidle')
            page.fill('#lu', user); page.fill('#lp', pw)
            page.click('#loginForm button')
            try:
                page.wait_for_selector('.login', state='detached', timeout=20000)
            except Exception:
                problems.append(f'[{user}] login did not complete: ' + page.inner_text('#lerr'))
                ctx.close(); continue
            for r in ROUTES:
                page.evaluate(f"location.hash = '#/{r}'")
                page.wait_for_timeout(350)
                visited += 1
                txt = page.inner_text('body')
                m = BAD_TEXT.search(txt)
                if m:
                    i = m.start(); problems.append(f'[{user}] #{r}: suspicious text "{txt[max(0,i-40):i+40]!r}"')
            # reload keeps session
            page.reload(wait_until='networkidle'); page.wait_for_timeout(800)
            if page.query_selector('.login'):
                problems.append(f'[{user}] session lost after reload')
            problems.extend(errs)
            ctx.close()
        # customer website (no login)
        ctx = browser.new_context(viewport={'width': 390, 'height': 844}); page = ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(f'[public] JS error: {e}'))
        page.goto(APP + '#/c', wait_until='networkidle'); page.wait_for_timeout(1000)
        txt = page.inner_text('body')
        if len(txt) < 200: problems.append('[public] customer website looks empty')
        if BAD_TEXT.search(txt): problems.append('[public] suspicious text on customer website')
        # the public site only receives what it needs (no staff data), and its pages still work
        pub = page.evaluate("fetch('/api/bootstrap',{cache:'no-store'}).then(r=>r.json())")
        if pub.get('employees') or pub.get('expenses') or pub.get('suppliers') or pub.get('payslips'): problems.append('[public] staff data is visible without signing in')
        web = {x.get('customerId') for x in pub.get('projects', []) if x.get('booking')}
        if any(c.get('id') not in web for c in pub.get('customers', [])): problems.append('[public] a customer without a website booking is visible without signing in')
        pages = ['#/c', '#/c/packages', '#/c/how', '#/c/past', '#/c/bookings']
        th = (pub.get('themes') or [{}])[0].get('id')
        if th: pages += ['#/c/date/' + th, '#/c/details']
        for h in pages:
            page.goto(APP + h, wait_until='networkidle'); page.wait_for_timeout(500)
            t = page.inner_text('body')
            if len(t) < 100 or BAD_TEXT.search(t): problems.append(f'[public] {h} looks broken')
        if page.evaluate('DB.themes.filter(t => t.seatPrice > 0 && t.metrePrice > 0).length') == 0: problems.append('[public] no priced themes on the customer website')
        problems.extend(errs); ctx.close()
        browser.close()

run()
print(f'screens opened: {visited}')
if problems:
    print('PROBLEMS:'); [print(' -', x[:300]) for x in problems]; sys.exit(1)
print('UI smoke test passed: no JS errors, no failed API calls, no broken text.')
