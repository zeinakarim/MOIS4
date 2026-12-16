"""Customer pricing flow: event type -> guests, space, metres, budget -> every theme priced -> book.
Usage: python3 tests/e2e_pricing.py http://localhost:8787"""
import sys
from playwright.sync_api import sync_playwright
base=sys.argv[1]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox']); pg=b.new_page(viewport={'width':1440,'height':900}); errs=[]
    pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('console',lambda m: m.type=='error' and errs.append(m.text))
    pg.goto(base+'/tables-erp.html#/c',wait_until='networkidle'); pg.wait_for_timeout(800)
    pg.click('[data-cp=ptype][data-v=engagement]'); pg.wait_for_timeout(500)
    pg.fill('#plG','50'); pg.fill('#plM','40'); pg.fill('#plB','35000'); pg.wait_for_timeout(400)
    fails = []
    def ok(name, cond): print(('PASS ' if cond else 'FAIL ') + name); cond or fails.append(name)
    exp = pg.evaluate("DB.themes.map(t => Math.round((50 * t.seatPrice + 40 * t.metrePrice) * DB.pricing.eventFactors.engagement)).sort((a,b)=>a-b)")
    shown = [int(''.join(c for c in x.inner_text() if c.isdigit())) for x in pg.query_selector_all('#thRes .pkf b')]
    ok('every theme is priced for the event', len(shown) == pg.evaluate('DB.themes.length') and len(shown) > 1)
    ok('price = (guests x seat + metres x metre) x event multiplier', shown == exp)
    ok('themes over budget are flagged', all((v > 35000) == ('Over budget' in c.inner_text()) for v, c in zip(shown, pg.query_selector_all('#thRes .pkc'))))
    pg.click('[data-cp=ptype][data-v=wedding]'); pg.wait_for_timeout(400)
    ok('changing the event type changes the prices', [int(''.join(c for c in x.inner_text() if c.isdigit())) for x in pg.query_selector_all('#thRes .pkf b')] != shown)
    pg.click('[data-cp=ptype][data-v=engagement]'); pg.wait_for_timeout(400)
    pg.click('[data-cp=pickTheme][data-v=t2]'); pg.wait_for_timeout(600)
    [x for x in pg.query_selector_all('button.day') if 'Free' in x.inner_text()][2].click(); pg.wait_for_timeout(300)
    pg.click('text=Continue to event details'); pg.wait_for_timeout(500)
    pg.click('[data-cp=demoFill]'); pg.wait_for_timeout(400);
    pg.click('[data-cp=toMeet]'); pg.wait_for_timeout(600); print(pg.evaluate('location.hash'))
    pg.query_selector_all('button.slot:not([disabled])')[0].click(); pg.wait_for_timeout(300)
    pg.click('[data-cp=confirm]'); pg.wait_for_timeout(3000); print(pg.evaluate('location.hash'));
    ok('booking confirmed', '/c/done/' in pg.evaluate('location.hash'))
    bk = pg.evaluate("(()=>{const p=DB.projects.find(x=>x.code===location.hash.split('/').pop());return {theme:p.themeId,g:p.guestCount,m:p.perimeterMetres,e:p.booking.eventType,q:p.booking.quotedPrice}})()")
    t2 = pg.evaluate("(()=>{const t=Q.theme('t2');return Math.round((50*t.seatPrice+40*t.metrePrice)*DB.pricing.eventFactors.engagement)})()")
    ok('booking stores theme, event type, metres and quoted price', bk == {'theme': 't2', 'g': 50, 'm': 40, 'e': 'engagement', 'q': t2})
    ok('deposit is based on the quoted price', ('of EGP ' + f'{t2:,}') in pg.inner_text('body'))
    pg.wait_for_timeout(2500); pg.reload(wait_until='networkidle'); pg.wait_for_timeout(1500)
    ok('booking was saved by the database', pg.evaluate("!!DB.projects.find(x=>x.code===location.hash.split('/').pop() && x.booking.quotedPrice)"))
    errs = [e for e in errs if 'ERR_TUNNEL' not in e and 'photos/' not in e]
    ok('no JS errors', not errs); print(errs)
    print('ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails))
    b.close()
