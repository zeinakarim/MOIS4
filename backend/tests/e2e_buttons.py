"""Clicks every button on every screen, for every demo login and the customer website.

For each click it records:
  - JavaScript errors and failed /api calls (other than FORBIDDEN)
  - buttons that did nothing visible (no DOM change, no navigation, no modal)
Buttons inside a dialog are clicked too (one level deep).

Usage:  python3 tests/e2e_buttons.py http://localhost:8791 [user ...]
"""
import sys, json
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8791').rstrip('/')
APP = BASE + '/tables-erp.html'
ALL_USERS = [('admin', 'admin123'), ('raghda', 'raghda123'), ('shereen', 'shereen123'), ('aliaa', 'aliaa123'),
             ('eventmanager', 'event123'), ('designer', 'designer123'), ('keeper', 'keeper123'), ('nour', 'nour123')]
ONLY = sys.argv[2:]
USERS = [u for u in ALL_USERS if not ONLY or u[0] in ONLY] + ([('public', None)] if not ONLY or 'public' in ONLY else [])
ROUTES = ['dashboard', 'pipeline', 'approvals', 'events', 'lookbook', 'customers', 'quotations', 'design', 'production',
          'resources', 'warehouse', 'checkout', 'logistics', 'finance', 'payroll', 'analytics', 'archive', 'settings', 'leads', 'calendar']
SKIP_ACTS = {'logout', 'lang', 'burger'}
CLICKABLE = '[data-act],[data-cp],[data-pf],button,a.btn'

JS_PREP = """() => { window.__mut = 0; if (!window.__mo) { window.__mo = new MutationObserver(m => window.__mut += m.length);
  window.__mo.observe(document.body, {subtree: true, childList: true, attributes: true, characterData: true}); }
  window.alert = window.confirm = () => true; window.prompt = () => 'test'; window.print = () => {}; }"""
JS_LIST = """(sel) => [...document.querySelectorAll(sel)].map((el, i) => { const r = el.getBoundingClientRect();
  const vis = r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden' && !el.disabled;
  const inModal = !!el.closest('.ov');
  return { i, vis, inModal, act: el.dataset.act || el.dataset.cp || el.dataset.pf || '', txt: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 40),
    form: !!el.closest('form') && (el.type === 'submit' || el.tagName === 'BUTTON' && !el.getAttribute('type')), tag: el.tagName,
    own: !!(el.dataset.act || el.dataset.cp || el.dataset.pf || el.dataset.mb !== undefined || el.hasAttribute('data-x') || el.onclick || el.getAttribute('href')) } })"""

problems, stats = [], {'clicks': 0, 'screens': 0}


def screens_for(page, user):
    if user == 'public':
        codes = page.evaluate("DB.projects.filter(p => p.booking).map(p => p.code).slice(0, 12)")
        s = ['#/c', '#/c/explore', '#/c/packages', '#/c/past', '#/c/how', '#/c/lead', '#/c/bookings'] + [f'#/c/my/{c}' for c in codes]
        closed = page.evaluate("(DB.projects.find(p => p.stage === 'closed' && p.booking) || {}).id")
        if closed: s.append(f'#/rate/{closed}')
        return [(x, None) for x in s]
    out = [('#/' + r, None) for r in ROUTES]
    # one project per stage, every tab
    projs = page.evaluate("""() => { const seen = {}, l = []; DB.projects.forEach(p => { if (!seen[p.stage]) { seen[p.stage] = 1; l.push(p.id); } }); return l; }""")
    for pid in projs:
        tabs = page.evaluate(f"(projTabs(Q.proj('{pid}')) || []).map(t => t[0])")
        for t in tabs:
            out.append((f'#/project/{pid}', t))
    return out


def open_screen(page, hash_, tab):
    page.evaluate("closeModal && closeModal()")
    if tab:
        page.evaluate(f"VS.projTab['{hash_.split('/')[-1]}'] = '{tab}'")
    page.evaluate(f"location.hash = '{hash_}'; if (typeof router === 'function' && !location.hash.startsWith('#/c') && !location.hash.startsWith('#/rate')) router();")
    page.wait_for_timeout(250)
    page.evaluate("window.scrollTo(0,0)")


def click_and_check(page, user, where, el_info, idx, sel, errs):
    before_hash = page.evaluate('location.hash')
    page.evaluate(JS_PREP)
    n_err = len(errs)
    loc = page.locator(sel).nth(idx)
    try:
        loc.click(timeout=2500, no_wait_after=True)
    except Exception as e:
        problems.append(f'[{user}] {where}: could not click "{el_info["txt"]}" ({el_info["act"]}) — {str(e).splitlines()[0][:120]}')
        return False
    page.wait_for_timeout(300)
    stats['clicks'] += 1
    for e in errs[n_err:]:
        problems.append(f'[{user}] {where}: clicking "{el_info["txt"]}" ({el_info["act"]}) → {e}')
    changed = page.evaluate('window.__mut') > 0 or page.evaluate('location.hash') != before_hash
    return changed


def test_user(browser, user, pw):
    ctx = browser.new_context(viewport=({'width': 390, 'height': 844} if __import__('os').environ.get('MOBILE') else {'width': 1440, 'height': 900}), accept_downloads=True)
    page = ctx.new_page(); errs = []
    page.on('pageerror', lambda e: errs.append(f'JS error: {e}'))
    page.on('response', lambda r: errs.append(f'HTTP {r.status} {r.request.method} {r.url.split("/api/")[-1][:60]}') if '/api/' in r.url and r.status >= 400 and r.status != 403 else None)
    page.on('dialog', lambda d: d.accept())
    page.on('popup', lambda p: p.close())
    page.goto(APP + ('#/c' if user == 'public' else ''), wait_until='networkidle'); page.wait_for_timeout(800)
    if user != 'public':
        page.fill('#lu', user); page.fill('#lp', pw); page.click('#loginForm button')
        page.wait_for_selector('.login', state='detached', timeout=20000); page.wait_for_timeout(500)
    seen = set()
    for hash_, tab in screens_for(page, user):
        where = hash_ + (f' [{tab} tab]' if tab else '')
        open_screen(page, hash_, tab); stats['screens'] += 1
        items = page.evaluate(JS_LIST, CLICKABLE)
        for it in items:
            if not it['vis'] or it['inModal'] or it['act'] in SKIP_ACTS or it['form']:
                continue
            key = (hash_.split('/')[1] if '/project/' not in hash_ else 'project:' + (tab or ''), it['act'] or it['txt'])
            if key in seen: continue
            seen.add(key)
            open_screen(page, hash_, tab)
            cur = page.evaluate(JS_LIST, CLICKABLE)
            # find same element again by position/label
            match = next((c for c in cur if c['i'] == it['i'] and c['txt'] == it['txt']), None) or next((c for c in cur if c['txt'] == it['txt'] and c['act'] == it['act'] and c['vis'] and not c['inModal']), None)
            if not match: continue
            changed = click_and_check(page, user, where, it, match['i'], CLICKABLE, errs)
            if not changed and it['tag'] != 'A':
                problems.append(f'[{user}] {where}: "{it["txt"]}" ({it["act"] or "no handler attribute"}) did nothing')
            # dialog buttons, one level
            if page.query_selector('.ov'):
                mitems = [m for m in page.evaluate(JS_LIST, '.ov [data-act],.ov [data-cp],.ov button,.ov a.btn') if m['vis']]
                for m in mitems:
                    if m['txt'] in ('×', 'Close', 'Cancel'): continue
                    if not page.query_selector('.ov'):  # reopen
                        open_screen(page, hash_, tab)
                        c2 = page.evaluate(JS_LIST, CLICKABLE)
                        mm = next((c for c in c2 if c['txt'] == it['txt'] and c['act'] == it['act'] and c['vis']), None)
                        if not mm: break
                        click_and_check(page, user, where, it, mm['i'], CLICKABLE, errs)
                        if not page.query_selector('.ov'): break
                    ch = click_and_check(page, user, where + f' › dialog "{it["txt"]}"', m, m['i'], '.ov [data-act],.ov [data-cp],.ov button,.ov a.btn', errs)
                    if not ch:
                        problems.append(f'[{user}] {where} › dialog "{it["txt"]}": "{m["txt"]}" did nothing (no message either)')
            page.evaluate("closeModal && closeModal()")
            if page.query_selector('.login'):  # got logged out somehow
                problems.append(f'[{user}] {where}: "{it["txt"]}" logged the user out'); page.fill('#lu', user); page.fill('#lp', pw); page.click('#loginForm button'); page.wait_for_timeout(1500)
    ctx.close()


with sync_playwright() as p:
    br = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    for u, pw in USERS:
        n = len(problems); test_user(br, u, pw)
        print(f'{u}: {len(problems) - n} problems', flush=True)
    br.close()
print(json.dumps(stats))
for x in dict.fromkeys(problems): print('-', x)
