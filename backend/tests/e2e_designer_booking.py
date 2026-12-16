import sys, json
from playwright.sync_api import sync_playwright
BASE=sys.argv[1]; fails=[]
def chk(n,c,d=''):
    print(('PASS ' if c else 'FAIL ')+n, d); 
    if not c: fails.append(n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox']); pg=b.new_page(viewport={'width':1440,'height':900}); errs=[]
    pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('console',lambda m: errs.append(m.text) if m.type=='error' else None)
    pg.goto(BASE+'/tables-erp.html',wait_until='networkidle'); pg.fill('#lu','designer'); pg.fill('#lp','designer123'); pg.click('#loginForm button'); pg.wait_for_selector('.login',state='detached')
    pg.wait_for_timeout(600)
    chk('designer has no Warehouse tab', pg.evaluate("![...document.querySelectorAll('nav a, aside a, .nav a')].some(a=>(a.getAttribute('href')||'')==='#/warehouse')"))
    chk('designer dashboard has a low-stock card', 'Low stock for my events' in pg.inner_text('body'))
    pg.evaluate("location.hash='#/warehouse'"); pg.wait_for_timeout(600)
    chk('warehouse screen is closed to the designer', pg.query_selector('[data-act=whSw]') is None)
    chk('designer has no New item button', pg.query_selector('[data-act=newItem]') is None)
    # a draft picking list project
    pid=pg.evaluate("DB.projects.find(p=>p.pickingList&&p.pickingList.status==='draft').id")
    pg.evaluate(f"location.hash='#/project/{pid}'"); pg.wait_for_timeout(600); pg.evaluate(f"VS.projTab['{pid}']='picking'; router()"); pg.wait_for_timeout(600)
    chk('booking panel is visible', pg.query_selector('#pbItem') is not None)
    # low-stock warning: the banner lists exactly the items the stock check finds low
    low=pg.evaluate(f"lowForEvent(Q.proj('{pid}')).map(x=>x.it.name)")
    txt=pg.evaluate("[...document.querySelectorAll('.banner.warn')].map(b=>b.innerText).join(' ')")
    chk('low-stock warning on the picking list', (not low and 'Low stock on' not in txt) or (low and 'Low stock on' in txt and all(n in txt for n in low)), str(low))
    n0=pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.length")
    item=pg.evaluate(f"(()=>{{const p=DB.projects.find(x=>x.id==='{pid}');const it=DB.inventory.find(i=>!p.pickingList.lines.some(l=>l.itemId===i.id)&&Q.availableFor(i.id,p.eventDate,p.id)>=2);return it.id}})()")
    free=pg.evaluate(f"Q.availableFor('{item}',DB.projects.find(p=>p.id==='{pid}').eventDate,'{pid}')")
    # too many
    pg.select_option('#pbItem',item); pg.fill('#pbQty',str(free+5)); pg.fill('#pbWhy','test'); pg.click('[data-act=pickAdd]'); pg.wait_for_timeout(300)
    chk('over-booking is refused', pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.length")==n0)
    # no reason
    pg.fill('#pbQty','2'); pg.fill('#pbWhy',''); pg.click('[data-act=pickAdd]'); pg.wait_for_timeout(300)
    chk('a reason is required', pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.length")==n0)
    # valid
    pg.fill('#pbWhy','extra pieces for the entrance'); pg.click('[data-act=pickAdd]'); pg.wait_for_timeout(1500)
    chk('booking adds a line', pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.length")==n0+1)
    held=pg.evaluate(f"Q.availableFor('{item}',DB.projects.find(p=>p.id==='{pid}').eventDate,'x')")
    chk('free stock on that date went down by 2', held==free-2, f'{free}->{held}')
    # persisted on the server
    pg.reload(wait_until='networkidle'); pg.wait_for_timeout(1000)
    chk('booking survives a reload (saved to the database)', pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.some(l=>l.itemId==='{item}'&&l.computedQty===2)"))
    # remove
    pg.evaluate(f"VS.projTab['{pid}']='picking'; location.hash='#/project/{pid}'; router()"); pg.wait_for_timeout(800)
    pg.click(f'[data-act=pickDel][data-pid="{pid}"]'); pg.wait_for_timeout(1500)
    chk('extra item can be removed', pg.evaluate(f"DB.projects.find(p=>p.id==='{pid}').pickingList.lines.length")==n0)
    # a custom event with no theme
    cp=pg.evaluate("(()=>{const p=DB.projects.find(x=>!x.themeId&&!x.pickingList&&!['closed','rejected','lost','cancelled'].includes(x.stage));return p?p.id:null})()")
    if cp:
        pg.evaluate(f"VS.projTab['{cp}']='picking'; location.hash='#/project/{cp}'; router()"); pg.wait_for_timeout(800)
        chk('custom event (no theme) can start a picking list', pg.query_selector('#pbItem') is not None)
    else: print('SKIP custom event (none in demo data)')
    chk('no JS errors', not errs, str(errs[:2])); b.close()
print('FAILED' if fails else 'ALL PASSED'); sys.exit(1 if fails else 0)
