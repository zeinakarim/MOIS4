"""Browser test of the new business flow, every role in its own browser:
new lead -> Aliaa's kickoff (times, pick, approve) -> appointment fee (customer says paid, finance confirms) -> designer meeting
-> terms -> quotation and contract draft -> finance approves funding -> founder's final OK -> 50 % deposit -> In Execution
-> customer change request (operations feasibility, finance answer, customer confirms), plus the new screens.
Usage: python3 e2e_new_flow.py http://localhost:8787"""
import sys, re
from playwright.sync_api import sync_playwright
BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8787').rstrip('/') + '/tables-erp.html'
fails, errs = [], []
def chk(name, ok, extra=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '  ' + str(extra)[:300]))
    if not ok: fails.append(name)

with sync_playwright() as p:
    br = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    def page(user=None, pw=None, hash_=''):
        ctx = br.new_context(viewport={'width': 1440, 'height': 950}); pg = ctx.new_page()
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('dialog', lambda d: d.accept())
        pg.goto(BASE + hash_, wait_until='networkidle'); pg.wait_for_timeout(700)
        if user:
            pg.fill('#lu', user); pg.fill('#lp', pw); pg.click('#loginForm button'); pg.wait_for_selector('.login', state='detached'); pg.wait_for_timeout(700)
        return pg
    def sync(pg):  # wait for the save queue, then reload the other browsers' data
        pg.wait_for_timeout(1500)
    def refresh(pg): pg.reload(wait_until='networkidle'); pg.wait_for_timeout(900)
    def body(pg): return pg.inner_text('body')
    def stage(pg, pid): return pg.evaluate(f"Q.proj('{pid}') && Q.proj('{pid}').stage")
    def tab(pg, pid, t): pg.evaluate(f"VS.projTab['{pid}']='{t}'; location.hash='#/project/{pid}'; router()"); pg.wait_for_timeout(700)

    # 1. customer: home -> new lead (name, mobile, address only)
    c = page(hash_='#/c')
    chk('customer home shows company information and terms placeholders', 'Company information' in body(c) and 'Terms and conditions' in body(c) and 'To be provided' in body(c))
    c.click('text=Start a booking >> nth=0'); c.wait_for_timeout(600)
    chk('lead form asks only for name, mobile and address (+ optional photos)', all(c.query_selector(s) for s in ['#ln', '#lp', '#la']) and not c.query_selector('#de') and not c.query_selector('#dbud'))
    c.fill('#ln', 'Test Customer'); c.fill('#lp', '+20 100 777 1234'); c.fill('#la', 'Villa 99, Road 1, Maadi, Cairo'); c.click('[data-cp=leadSend]'); c.wait_for_timeout(2500)
    code = c.evaluate("location.hash.split('/').pop()"); pid = c.evaluate(f"(DB.projects.find(x=>x.code==='{code}')||{{}}).id")
    chk('lead created as New Lead with no event date', bool(pid) and stage(c, pid) == 'new_lead' and c.evaluate(f"Q.proj('{pid}').eventDate") is None, code)
    c.goto(BASE + '#/c/my/' + code, wait_until='networkidle'); c.wait_for_timeout(900)
    chk('customer dashboard: Aliaa will send kickoff times', 'Aliaa will send you times' in body(c))

    # 2. Aliaa: leads screen, send times
    a = page('aliaa', 'aliaa123')
    chk('Aliaa has a Leads screen and no Finance', a.query_selector('a[href="#/leads"]') is not None and a.query_selector('a[href="#/finance"]') is None)
    a.evaluate("location.hash='#/leads'"); a.wait_for_timeout(700)
    chk('new lead is listed for Aliaa', 'Test Customer' in body(a))
    tab(a, pid, 'lead'); a.click('[data-act=kickSend]'); a.wait_for_timeout(400)
    a.evaluate("(()=>{const d=document.querySelectorAll('.kd'),t=document.querySelectorAll('.kt');d[0].value=isoAdd(2);t[0].value='12:00';d[1].value=isoAdd(3);t[1].value='16:30';})()")
    a.fill('#kz', 'https://zoom.us/j/123'); a.click('.modal button.b1'); a.wait_for_timeout(1200); sync(a)
    chk('sending times moves the lead to Kickoff Meeting', stage(a, pid) == 'kickoff')
    chk('Approve is disabled until the customer picks a time', a.query_selector('[data-act=kickDecide][data-ok="1"][disabled]') is not None)

    # 3. customer picks a time
    refresh(c); chk('customer sees the offered times', 'Pick a time for your Zoom kickoff' in body(c))
    c.click('[data-cp=kickPick] >> nth=0'); c.wait_for_timeout(1500)
    chk('customer sees the booked kickoff and Zoom link', 'Zoom call with Aliaa' in body(c) and c.query_selector('a[href="https://zoom.us/j/123"]') is not None)

    # 4. Aliaa approves
    refresh(a); tab(a, pid, 'lead'); a.click('[data-act=kickDecide][data-ok="1"]'); a.wait_for_timeout(400); a.click('.modal button.b1'); a.wait_for_timeout(1200); sync(a)
    chk('Aliaa approval moves it to Appointment Fee', stage(a, pid) == 'fee')

    # 5. customer: event approved, book a designer meeting, fee to be determined
    refresh(c); b = body(c)
    chk('customer sees "Event approved, book a designer meeting"', 'Event approved, book a designer meeting' in b)
    chk('appointment fee shows "Deposit: to be determined"', 'Deposit: to be determined' in b)
    chk('only InstaPay and bank transfer are offered', c.evaluate("[...document.querySelectorAll('#pm_fee option')].map(o=>o.text).join()") == 'InstaPay,Bank transfer')
    c.fill('#pr_fee', 'IP-1234'); c.click('[data-cp=paidSent]'); c.wait_for_timeout(1500)
    chk('customer is told finance will confirm', 'Finance will confirm' in body(c))
    chk('designer meeting cannot be booked before the fee is confirmed', c.query_selector('[data-cp=mpSlot]') is None)

    # 6. Raghda (finance + internal operations) confirms the fee
    r = page('raghda', 'raghda123')
    chk('Raghda is notified of the hand-off', 'appointment fee' in body(r).lower() or 'Appointment Fee' in body(r))
    chk('Raghda sees finance and operations on her dashboard', 'Operations' in body(r) and 'Internal operations' in body(r))
    tab(r, pid, 'lead'); r.click('[data-act=feeConfirm]'); r.wait_for_timeout(400); r.click('.modal button.b1'); r.wait_for_timeout(1200); sync(r)
    chk('fee confirmed moves it to Designer Meeting', stage(r, pid) == 'designer_meeting')

    # 7. customer books the designer meeting
    refresh(c); chk('customer can now book the designer meeting', c.query_selector('[data-cp=mpSlot]:not([disabled])') is not None)
    c.click('[data-cp=mpSlot]:not([disabled]) >> nth=0'); c.wait_for_timeout(1500)
    meet = c.evaluate(f"Q.proj('{pid}').booking.meeting")
    chk('designer meeting is booked with the assigned designer', bool(meet) and meet.get('status') == 'scheduled', meet)

    # 8. designer: calendar, meeting done
    d = page('nour', 'nour123'); d.evaluate("location.hash='#/calendar'"); d.wait_for_timeout(700)
    off = 0
    while 'Test Customer' not in body(d) and off < 2: d.click('[data-act=calM][data-v="1"]'); d.wait_for_timeout(400); off += 1
    chk('designer calendar shows the meeting', 'Designer meeting · Test Customer' in body(d))
    tab(d, pid, 'booking'); d.click('[data-act=bkMeetDone]'); d.wait_for_timeout(1200); sync(d)

    # 9. customer accepts the terms
    refresh(c); chk('terms and conditions appear after the designer meeting', 'I accept the terms and conditions' in body(c))
    c.click('[data-cp=termsOk]'); c.wait_for_timeout(1500)

    # 10. founder sets the event and finance prepares the quotation
    ad = page('admin', 'admin123')
    ad.evaluate(f"(()=>{{const p=Q.proj('{pid}');p.eventDate=isoAdd(20);p.guestCount=40;p.chairCount=40;p.tableCount=4;p.themeId='t2';saveDB();}})()"); sync(ad)
    refresh(r); tab(r, pid, 'quotes'); r.click('[data-act=newQuote]'); r.wait_for_timeout(1000)
    r.click('[data-act=qStd]'); r.wait_for_timeout(400); r.fill('#sq', '40'); r.click('.modal button.b1'); r.wait_for_timeout(1000)
    r.fill('#qProfit', '60'); r.press('#qProfit', 'Tab'); r.wait_for_timeout(800)
    r.click('[data-act=qStatus][data-s=sent]'); r.wait_for_timeout(1200); sync(r)
    chk('sending the quotation moves it to Quotation', stage(r, pid) == 'quotation', stage(r, pid))
    tab(r, pid, 'contract'); chk('finance can pull the contract draft', 'Event styling agreement' in body(r) and 'Contract terms' in body(r))

    # 11. customer accepts; contract draft in Documents
    refresh(c); c.goto(BASE + '#/c/my/' + code + '/documents', wait_until='networkidle'); c.wait_for_timeout(900)
    chk('customer sees the contract draft', 'Event styling agreement' in body(c))
    c.click('[data-cp=acceptQ] >> nth=0'); c.wait_for_timeout(1500)

    # 12. finance approves the funding (approval 2), 13. founder gives the final OK
    refresh(r); tab(r, pid, 'quotes'); r.click('[data-act=qConfirm]'); r.wait_for_timeout(1200); sync(r)
    refresh(ad); ad.evaluate("location.hash='#/approvals'"); ad.wait_for_timeout(800)
    btn = ad.query_selector(f'[data-act=approve][data-pid="{pid}"]'); chk('event waits for the founder\'s final OK', btn is not None)
    btn.click(); ad.wait_for_timeout(500); chk('approval dialog is the final OK', 'Final OK' in ad.inner_text('.modal'))
    if ad.query_selector('#acc'): ad.check('#acc'); ad.fill('#apn', 'ok')
    ad.click('.modal button.b1'); ad.wait_for_timeout(1200); sync(ad)
    chk('final OK moves it to Event Approved', stage(ad, pid) == 'approved')

    # 14. customer pays the 50 % deposit
    refresh(c); c.goto(BASE + '#/c/my/' + code, wait_until='networkidle'); c.wait_for_timeout(900)
    dep = c.evaluate(f"Q.depositDue(Q.proj('{pid}'))"); fp = c.evaluate(f"Q.finalPrice(Q.proj('{pid}'))")
    chk('deposit is 50 % of the price', abs(dep - round(fp * 0.5)) < 1, (dep, fp))
    chk('customer is asked for the 50 % deposit', 'Pay the 50 % deposit' in body(c))
    c.fill('#pr_deposit', 'BT-77'); c.click('[data-cp=paidSent]'); c.wait_for_timeout(1500)

    # 15. finance records the deposit, founder moves to In Execution
    refresh(r); tab(r, pid, 'payments'); r.click('[data-act=addPay]'); r.wait_for_timeout(400)
    chk('finance payment methods are InstaPay and bank transfer only', r.evaluate("[...document.querySelectorAll('#ym option')].map(o=>o.text).join()") == 'InstaPay,Bank transfer')
    r.click('.modal button.b1'); r.wait_for_timeout(1200); sync(r)
    refresh(ad); ad.evaluate("location.hash='#/pipeline'"); ad.wait_for_timeout(800)
    ad.click(f'[data-act=mvStage][data-pid="{pid}"][data-dir="1"]'); ad.wait_for_timeout(1200); sync(ad)
    chk('deposit lets the event move to In Execution', stage(ad, pid) == 'won')
    refresh(c); chk('customer sees the balance due 48 hours before', 'due by' in body(c))

    # 16. change request: +10 guests -> operations feasibility -> finance answer -> customer confirms
    c.click('[data-cp=chgReq]'); c.wait_for_timeout(400); c.fill('#cg', '50'); c.click('.modal button.b1'); c.wait_for_timeout(1500)
    s_ = page('shereen', 'shereen123'); tab(s_, pid, 'booking')
    chk('operations sees the change request', 'Change requests from the customer' in body(s_))
    s_.click('[data-act=chgFeas][data-ok="1"]'); s_.wait_for_timeout(400); s_.click('.modal button.b1'); s_.wait_for_timeout(1200); sync(s_)
    refresh(r); tab(r, pid, 'booking'); r.click('[data-act=chgAnswer]'); r.wait_for_timeout(400); r.fill('#cx', '1500'); r.click('.modal button.b1'); r.wait_for_timeout(1200); sync(r)
    refresh(c); chk('customer sees the extra cost', '+EGP' in body(c).replace('\u00a0', ' ') or '1,500' in body(c))
    c.click('[data-cp=chgOk]'); c.wait_for_timeout(1500)
    chk('confirmed change updates the guests', c.evaluate(f"Q.proj('{pid}').guestCount") == 50)

    # 17. the other new screens
    tab(r, pid, 'analytics'); b = body(r)
    chk('per-event analytics: margin vs target, direct costs, cash flow', 'Margin vs' in b and 'indirect costs excluded' in b and 'Cash flow during the event' in b)
    r.evaluate("VS.finTab='margins'; location.hash='#/finance'; router()"); r.wait_for_timeout(700)
    chk('Finance → Margins lists every event against the target', 'Margin per event' in body(r) and ('Below target' in body(r) or 'On target' in body(r)))
    tab(r, pid, 'todo'); r.fill('#todoI', 'Call the florist'); r.press('#todoI', 'Enter'); r.wait_for_timeout(800)
    r.check('[data-act2=todoTick]'); r.wait_for_timeout(800)
    chk('to-do list: add and tick', r.evaluate(f"(Q.proj('{pid}').todos||[]).some(x=>x.text==='Call the florist'&&x.doneAt)"))
    tab(s_, 'p1', 'resources'); chk('resources show past workers to rehire', 'Worked with us before' in body(s_))
    if s_.query_selector('[data-act=rehire]'):
        n0 = s_.evaluate("Q.proj('p1').resources.length"); s_.click('[data-act=rehire] >> nth=0'); s_.wait_for_timeout(800)
        chk('rehire adds the person to the event', s_.evaluate("Q.proj('p1').resources.length") == n0 + 1)
    s_.evaluate("location.hash='#/dashboard'"); s_.wait_for_timeout(700)
    chk('operations dashboard: rentals, suppliers, flooring and pending production', 'External operations' in body(s_) and 'Pending production for picking lists' in body(s_))
    ad.evaluate("location.hash='#/settings'"); ad.wait_for_timeout(700)
    chk('settings: booking, payment and cancellation rules', 'Booking, payment and cancellation rules' in body(ad))
    tab(ad, pid, 'lead'); chk('cancellation rules show on the event', 'Small event' in body(ad) or 'Big event' in body(ad))
    chk('hand-off notifications were created', ad.evaluate(f"DB.notifications.filter(n=>n.projectId==='{pid}').length") >= 5)
    chk('no JavaScript errors', not errs, errs[:3])
    br.close()
print('ALL PASSED' if not fails else f'{len(fails)} FAILED')
