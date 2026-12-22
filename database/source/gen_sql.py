"""Generates the Tables ERP PostgreSQL schema + API functions from one spec.
Output: database/01_schema.sql, database/02_api.sql
Types: t text, n numeric, b bool, bf bool not null default false, d date (YYYY-MM-DD), ms timestamptz from JS epoch-ms, j jsonb,
       r reference text ('' -> null), with optional FK target table.
"""
import os, re

class F:  # field
    def __init__(s, path, col, typ, fk=None, comment=None):
        s.path, s.col, s.typ, s.fk, s.comment = path, col, typ, fk, comment
class Child:  # array of objects -> child table (parent_fk, position)
    def __init__(s, key, table, fields, children=None, ones=None, comment=None):
        s.key, s.table, s.fields, s.children, s.ones, s.comment = key, table, fields, children or [], ones or [], comment
class One:  # nested object -> 1:1 table keyed by the parent id
    def __init__(s, key, table, fields, children=None, ones=None, comment=None):
        s.key, s.table, s.fields, s.children, s.ones, s.comment = key, table, fields, children or [], ones or [], comment
class Scalars:  # array of strings -> child table
    def __init__(s, key, table, col, fk=None, comment=None):
        s.key, s.table, s.col, s.fk, s.comment = key, table, col, fk, comment
class E:  # top-level collection
    def __init__(s, coll, table, fields, children=None, ones=None, scalars=None, comment=None):
        s.coll, s.table, s.fields, s.children, s.ones, s.scalars, s.comment = coll, table, fields, children or [], ones or [], scalars or [], comment

T, N, B, BF, D, MS, J, R = 't', 'n', 'b', 'bf', 'd', 'ms', 'j', 'r'
def f(path, col=None, typ=T, fk=None):
    if col is None: col = re.sub(r'([A-Z])', r'_\1', path.split('.')[-1]).lower()
    return F(path, col, typ, fk)

SPEC = [
  E('users', 'users', [f('username'), f('name', 'full_name'), f('grants.pipelineEdit', 'grant_pipeline_edit', BF), f('grants.approveEvents', 'grant_approve_events', BF),
     f('grants.pipelineView', 'grant_pipeline_view', BF), f('rating', typ=N), f('eventsDone', typ=N), f('specialty')],
    scalars=[Scalars('roles', 'user_roles', 'role', comment='Role(s) held by each user: admin, finance, operations, event_manager, designer, keeper, leads')],
    comment='Staff accounts. Passwords are stored only as bcrypt hashes (pgcrypto).'),
  E('customers', 'customers', [f('name'), f('primaryPhone', 'phone'), f('email'), f('address'), f('source'), f('notes'), f('contactName'), f('contactPhone')],
    comment='Customers (individuals and companies) and their on-site contact.'),
  E('suppliers', 'suppliers', [f('name'), f('category'), f('phone'), f('location'), f('services'), f('leadTimeDays', typ=N), f('rating', typ=N), f('notes')],
    comment='Production contacts: carpenters, florists, printers, transport…'),
  E('inventory', 'inventory_items', [f('name'), f('code'), f('category'), f('type', 'item_type'), f('total', 'total_qty', N), f('reserved', 'reserved_qty', N), f('needsRepair', 'needs_repair_qty', N),
     f('location'), f('condition', 'item_condition'), f('notes'), f('warehouse'), f('unit'), f('reorderLevel', typ=N), f('unitCost', typ=N), f('maintenanceCost', typ=N),
     f('supplier', 'supplier_name'), f('purchaseDate'), f('photoName'), f('image', 'image_data', J), f('outOfStockReport', typ=J)],
    comment='Warehouse stock. Available = total − reserved − needs repair − out at events.'),
  E('themes', 'themes', [f('name'), f('subtitle'), f('c1', 'color_1'), f('c2', 'color_2'), f('cover', 'cover_image', J), f('photos', typ=J), f('createdAt', typ=MS),
                            f('seatPrice', 'price_per_seat', typ=N), f('metrePrice', 'price_per_metre', typ=N)],
    children=[Child('requirements', 'theme_requirements', [f('itemId', 'item_id', R, 'inventory_items'), f('basis'), f('qty', typ=N)],
                    comment='Stock a theme needs, per chair / table / guest / metre or fixed. Drives every picking list.')],
    scalars=[Scalars('categoryIds', 'theme_categories', 'category')], comment='Lookbook themes. Price per seat and per metre set the website price for every event type.'),
  E('resources', 'resources', [f('type', 'resource_type'), f('name'), f('phone'), f('idNumber'), f('plateNumber'), f('vehicle'), f('rate', typ=N), f('rateUnit'),
     f('supplierId', 'supplier_id', R, 'suppliers'), f('notes'), f('status'), f('location'), f('updatedAt', typ=MS)],
    comment='Drivers, trucks, contractors and other bookable resources (ID / plate kept for permits).'),
  E('standardCosts', 'standard_costs', [f('name'), f('kind'), f('unit'), f('unitCost', typ=N), f('costKnown', typ=B), f('supplierId', 'supplier_id', R, 'suppliers'),
     f('categoryIds', typ=J), f('themeIds', typ=J), f('notes'), f('updatedAt', typ=MS)],
    comment='Reusable costs: standard elements and previously produced items (cost may be unknown).'),
  E('packages', 'packages', [f('name'), f('notes'), f('public', 'is_public', BF), f('eventType'), f('style'), f('space'), f('maxGuests', typ=N), f('fromPrice', typ=N),
     f('themeId', 'theme_id', R, 'themes'), f('c1', 'color_1'), f('c2', 'color_2'), f('badge')],
    children=[Child('items', 'package_items', [f('itemId', 'item_id', R, 'inventory_items'), f('qty', typ=N)])], comment='Website packages and as-is templates.'),
  E('projects', 'projects', [f('code'), f('customerId', 'customer_id', R, 'customers'), f('title'), f('categoryId', 'category'), f('themeId', 'theme_id', R, 'themes'), f('stage'),
     f('eventDate', typ=D), f('venueName'), f('guestCount', typ=N), f('chairCount', typ=N), f('tableCount', typ=N), f('perimeterMetres', typ=N), f('budget', typ=N),
     f('eventManagerId', 'event_manager_id', R, 'users'), f('ownerId', 'owner_id', R, 'users'), f('notes'), f('createdAt', 'created_on', D), f('rushApproved', typ=B),
     f('rushApprovedBy'), f('rushApprovedAt', typ=MS), f('depositAmount', typ=N), f('history', 'is_history', B), f('siteVisitWaived', typ=J), f('files', typ=J)],
    children=[Child('resources', 'project_resources', [f('resourceId', 'resource_id', R, 'resources'), f('type', 'line_type'), f('description'), f('qty', typ=N), f('unitCost', typ=N), f('costKnown', typ=B)],
                    comment='Resources booked on an event; they feed the quotation.'),
              Child('communications', 'project_communications', [f('at', typ=MS), f('by', 'logged_by'), f('channel'), f('note')]),
              Child('payFollowUps', 'payment_follow_ups', [f('at', typ=MS), f('by', 'logged_by'), f('channel'), f('note'), f('nextDate', typ=D)], comment='Finance reminders for unpaid balances.')],
    ones=[One('approval', 'event_approvals', [f('status'), f('byUserId', 'by_user_id', R, 'users'), f('byName'), f('at', 'decided_at', MS), f('note'), f('marginPctAtApproval', typ=N),
               f('costComplete', typ=B), f('belowMarginAcknowledged', typ=B)], comment='The business decision that authorises stock, money and staff.'),
          One('venueVisit', 'venue_visits', [f('visitedAt', 'visited_on', D), f('dimensions'), f('gps'), f('layoutNotes'), f('restrictions')]),
          One('pickingList', 'picking_lists', [f('status'), f('preparedBy', typ=J), f('authorisedBy'), f('authorisedAt', typ=MS)],
              children=[Child('lines', 'picking_list_lines', [f('itemId', 'item_id', R, 'inventory_items'), f('basis'), f('perUnit', typ=N), f('computedQty', typ=N), f('adjustQty', typ=N),
                              f('adjustReason'), f('authorisedQty', typ=N), f('issuedQty', typ=N), f('returnedQty', typ=N)], comment='Theme requirement × event counts; issued/returned filled by Check-out.'),
                        Child('changes', 'picking_list_changes', [f('id', 'change_id'), f('itemId', 'item_id', R, 'inventory_items'), f('delta', typ=N), f('reason'), f('by', 'requested_by'),
                              f('at', 'requested_at', MS), f('status'), f('decidedBy'), f('decidedAt', typ=MS)], comment='Changes to an authorised list, approved by Operations.')],
              comment='One picking list per event; locked once authorised.'),
          One('booking', 'bookings', [f('source'), f('packageId', 'package_id', R, 'packages'), f('styleId', 'style_package_id', R, 'packages'), f('timeOfDay'), f('palette'), f('space'),
               f('address'), f('area'), f('accessNotes'), f('budgetBand'), f('eventType', 'event_type'), f('metres', typ=N), f('quotedPrice', 'quoted_price', typ=N), f('extra', 'extra_notes'), f('inspiration', 'inspiration_photos', J), f('designerId', 'designer_id', R, 'users'),
               f('createdAt', typ=MS), f('meeting.date', 'meeting_date', D), f('meeting.time', 'meeting_time'), f('meeting.mode', 'meeting_mode'), f('meeting.notes', 'meeting_notes'),
               f('meeting.status', 'meeting_status'), f('meeting.doneAt', 'meeting_done_at', MS), f('notices', typ=J)],
              children=[Child('messages', 'booking_messages', [f('from', 'sender_type'), f('name', 'sender_name'), f('text', 'body'), f('at', 'sent_at', MS)])],
              ones=[One('siteVisit', 'booking_site_visits', [f('date', 'visit_date', D), f('time', 'visit_time'), f('status'), f('by', 'proposed_by'), f('visitor'), f('at', 'proposed_at', MS),
                         f('confirmedAt', typ=MS), f('alts', 'alternatives', J), f('suggested', 'customer_suggestion', J)])],
              comment='Bookings made by customers on the website (package, home, designer meeting, site visit).')],
    comment='One row per event project; stage follows New Lead → Lead Approved → Requirements → Venue Visit → Quotation → Event Approved → In Execution → Closed.'),
  E('quotations', 'quotations', [f('projectId', 'project_id', R, 'projects'), f('version', typ=N), f('isCurrent', typ=B), f('status'), f('createdAt', 'created_on', D), f('decidedAt', 'decided_on', D),
     f('profitPercent', 'markup_percent', N), f('customerAcceptedAt', typ=MS), f('financeConfirmedBy'), f('financeConfirmedAt', typ=MS)],
    children=[Child('lines', 'quotation_lines', [f('id', 'line_id'), f('type', 'line_type'), f('description'), f('basis'), f('qty', typ=N), f('unitCost', typ=N), f('costKnown', typ=B),
                    f('standardCostId', 'standard_cost_id', R, 'standard_costs'), f('resourceId', 'resource_id', R, 'resources')],
                    comment='Cost-plus lines: per chair, per metre, per m², production, contractors, drivers & trucks, other.')],
    comment='Quotation versions. Price = (lines + overhead per event) × (1 + markup %).'),
  E('designs', 'design_boards', [f('projectId', 'project_id', R, 'projects'), f('title'), f('status'), f('feel'), f('formality'), f('colors'), f('textures'), f('lighting'), f('notes'),
     f('updatedAt', typ=MS), f('images', typ=J)]),
  E('chains', 'production_chains', [f('projectId', 'project_id', R, 'projects'), f('title'), f('notes'), f('createdAt', typ=MS)],
    children=[Child('steps', 'production_chain_steps', [f('id', 'step_id'), f('supplierId', 'supplier_id', R, 'suppliers'), f('task'), f('status'), f('doneAt', typ=MS)])]),
  E('productionRequests', 'production_requests', [f('projectId', 'project_id', R, 'projects'), f('title'), f('notes'), f('requestedBy'), f('createdAt', typ=MS), f('status'),
     f('chainId', 'chain_id', R, 'production_chains'), f('decisionNote')]),
  E('dispatches', 'dispatches', [f('projectId', 'project_id', R, 'projects'), f('driverId', 'driver_id', R, 'resources'), f('truckId', 'truck_id', R, 'resources'), f('direction'), f('status'),
     f('eventManagerId', 'event_manager_id', R, 'users'), f('createdAt', typ=MS), f('notes'), f('validated', typ=B), f('validatedBy'), f('validatedAt', typ=MS), f('flagged', typ=B), f('flagNote'),
     f('manifestItems', typ=J), f('manifestSignedOffAt', typ=MS), f('manifestSignedOffBy'), f('vehicleNeeded'), f('arrivalWindow'), f('accessInstructions'), f('driverAckAt', typ=MS),
     f('driverAckBy'), f('returnedAt', typ=MS), f('returnedBy'), f('repairs', 'repairs_logged', J)],
    children=[Child('statusHistory', 'dispatch_status_events', [f('status'), f('at', 'changed_at', MS), f('by', 'changed_by')])],
    comment='Outbound and return trips. Status is moved by the event manager; gates: keeper validation, manifest, driver acknowledgement.'),
  E('stockMovements', 'stock_movements', [f('kind'), f('reason'), f('itemId', 'item_id', R, 'inventory_items'), f('qty', typ=N), f('projectId', 'project_id', R, 'projects'), f('by', 'done_by'), f('at', 'moved_at', MS)],
    comment='Every piece that leaves or returns: event issue, return, repair.'),
  E('payments', 'payments', [f('projectId', 'project_id', R, 'projects'), f('kind'), f('amount', typ=N), f('dueDate', typ=D), f('receivedAt', 'received_on', D), f('method'), f('note'), f('recordedBy')],
    comment='Customer payments: deposit, balance, refund.'),
  E('expenses', 'expenses', [f('date', 'expense_date', D), f('category'), f('description'), f('amount', typ=N), f('projectId', 'project_id', R, 'projects'), f('basis'), f('authorisedBy'), f('status')],
    comment='Spending, released against an approved basis (event budget, overhead or payroll).'),
  E('employees', 'employees', [f('name'), f('title', 'job_title'), f('department'), f('baseSalary', typ=N), f('startDate', typ=D), f('phone'), f('status'), f('notes')]),
  E('payslips', 'payslips', [f('employeeId', 'employee_id', R, 'employees'), f('name', 'employee_name'), f('period'), f('baseSalary', typ=N), f('deductions', typ=J), f('bonus', typ=N), f('bonusNote'),
     f('status'), f('paidDate', typ=D), f('expenseId', 'expense_id', R, 'expenses'), f('createdAt', typ=MS)]),
  E('ratings', 'ratings', [f('projectId', 'project_id', R, 'projects'), f('customerId', 'customer_id', R, 'customers'), f('score', typ=N), f('comment'), f('submittedAt', typ=MS),
     f('followUp.status', 'follow_up_status'), f('followUp.action', 'follow_up_action'), f('followUp.note', 'follow_up_note'), f('followUp.byName', 'follow_up_by')],
    comment='Customer ratings after the event; ≤ 2 stars opens a follow-up.'),
  E('messages', 'team_messages', [f('name', 'author'), f('role', 'author_role'), f('text', 'body'), f('createdAt', typ=MS)], comment='The shared Team Board.'),
  E('notifications', 'notifications', [f('to', 'to_roles', J), f('text', 'body'), f('projectId', 'project_id', R, 'projects'), f('at', 'created_at', MS), f('readBy', 'read_by', J)]),
]
SETTINGS_KEYS = ['config', 'pricing', 'meta', 'calendarBlocks', 'repairs']

# -------- write rules: which staff roles may change each collection (enforced in api_sync) --------
WRITE_RULES = {
  'users': ['admin'], 'customers': ['admin'], 'suppliers': ['admin', 'operations'], 'inventory': ['admin', 'keeper'], 'themes': ['admin', 'designer'],
  'resources': ['admin', 'operations', 'event_manager'], 'standardCosts': ['admin', 'operations', 'finance'], 'packages': ['admin'],
  'projects': ['admin', 'finance', 'operations', 'event_manager', 'designer', 'keeper', 'leads'], 'quotations': ['admin', 'finance'], 'designs': ['admin', 'designer'],
  'chains': ['admin', 'operations'], 'productionRequests': ['admin', 'operations', 'designer'], 'dispatches': ['admin', 'operations', 'event_manager', 'keeper', 'designer'],
  'stockMovements': ['admin', 'keeper'], 'payments': ['admin', 'finance'], 'expenses': ['admin', 'finance'], 'employees': ['admin', 'finance'], 'payslips': ['admin', 'finance'],
  'ratings': ['admin', 'finance'], 'messages': ['admin', 'finance', 'operations', 'event_manager', 'designer', 'keeper', 'leads'],
  'notifications': ['admin', 'finance', 'operations', 'event_manager', 'designer', 'keeper', 'leads'],
  '_settings': ['admin'],
}

SQLT = {T: 'text', N: 'numeric', B: 'boolean', BF: 'boolean not null default false', D: 'date', MS: 'timestamptz', J: 'jsonb', R: 'text'}
def w(path):  # jsonb accessor for a (possibly dotted) path on variable o
    parts = path.split('.'); return "o->'" + parts[0] + "'" if len(parts) == 1 else "o#>'{" + ','.join(parts) + "}'"
def wexpr(fld, var='o'):
    a = w(fld.path).replace('o->', var + '->').replace('o#>', var + '#>')
    return {T: f'_t({a})', N: f'_n({a})', B: f'_b({a})', BF: f'coalesce(_b({a}),false)', D: f'_d({a})', MS: f'_ms({a})', J: f'_j({a})', R: f'_r({a})'}[fld.typ]
def rexpr(fld, alias):
    c = f'{alias}.{fld.col}'
    return {D: f"to_char({c},'YYYY-MM-DD')", MS: f"(round(extract(epoch from {c})*1000))::bigint"}.get(fld.typ, c)

ALL_TABLES = []  # (table, comment)
FKS = []
def cols_ddl(fields):
    out = []
    for x in fields:
        out.append(f'  {x.col} {SQLT[x.typ]}')
        if x.fk: FKS.append(x)
    return out

def topkeys(fields, children, ones, scalars=()):
    ks = set(x.path.split('.')[0] for x in fields) | set(c.key for c in children) | set(o.key for o in ones) | set(s.key for s in scalars)
    return sorted(ks)

def build_obj(fields, alias, children, ones, parent_ref, scalars=(), extra_alias=None):
    """SQL expression building the JS object for one row."""
    groups, plain = {}, []
    for x in fields:
        ps = x.path.split('.')
        if len(ps) == 1: plain.append((ps[0], rexpr(x, alias)))
        else: groups.setdefault(ps[0], []).append((ps[1], x))
    pairs = [(k, v) for k, v in plain]
    for g, items in groups.items():
        inner = 'jsonb_build_object(' + ', '.join(f"'{k}', {rexpr(x, alias)}" for k, x in items) + ')'
        if all(x.typ == BF for _, x in items): pairs.append((g, inner))
        else:
            cond = ' and '.join(f'{alias}.{x.col} is null' for _, x in items)
            pairs.append((g, f"case when {cond} then null else {inner} end"))
    for c in children:
        ca = 'c_' + c.table
        pairs.append((c.key, f"(select coalesce(jsonb_agg({build_obj(c.fields, ca, c.children, c.ones, ca + '.parent_id', extra_alias=ca)} order by {ca}.position), '[]'::jsonb) from {c.table} {ca} where {ca}.parent_id = {parent_ref})"))
    for o in ones:
        oa = 'o_' + o.table
        pairs.append((o.key, f"(select {build_obj(o.fields, oa, o.children, o.ones, oa + '.parent_id', extra_alias=oa)} from {o.table} {oa} where {oa}.parent_id = {parent_ref})"))
    for s in scalars:
        sa = 's_' + s.table
        pairs.append((s.key, f"(select coalesce(jsonb_agg({sa}.{s.col} order by {sa}.position), '[]'::jsonb) from {s.table} {sa} where {sa}.parent_id = {parent_ref})"))
    chunks = [pairs[i:i + 45] for i in range(0, len(pairs), 45)]
    built = ' || '.join('jsonb_build_object(' + ', '.join(f"'{k}', {v}" for k, v in ch) + ')' for ch in chunks)
    ea = extra_alias or alias
    return f"(coalesce({ea}.other_fields, '{{}}'::jsonb) || {built})"

def save_children(children, ones, parent_expr, var, depth, scalars=()):
    sql = []
    for c in children:
        v2 = f'x{depth}'
        cols = ', '.join(['parent_id', 'position', 'other_fields'] + [x.col for x in c.fields])
        keys = topkeys(c.fields, c.children, c.ones)
        vals = ', '.join([parent_expr, 'ord', f"{v2} - array[{', '.join(repr(k) for k in keys)}]::text[]"] + [wexpr(x, v2) for x in c.fields])
        sql.append(f"  delete from {c.table} where parent_id = {parent_expr};")
        sql.append(f"  insert into {c.table} ({cols}) select {vals} from jsonb_array_elements(case when jsonb_typeof({var}->'{c.key}') = 'array' then {var}->'{c.key}' else '[]'::jsonb end) with ordinality e({v2}, ord) where jsonb_typeof({v2}) = 'object';")
        if c.children or c.ones: raise Exception('nested children of arrays not supported')
    for o in ones:
        v2 = f'y{depth}'
        cols = ', '.join(['parent_id', 'other_fields'] + [x.col for x in o.fields])
        keys = topkeys(o.fields, o.children, o.ones)
        vals = ', '.join([parent_expr, f"{v2} - array[{', '.join(repr(k) for k in keys)}]::text[]"] + [wexpr(x, v2) for x in o.fields])
        sql.append(f"  delete from {o.table} where parent_id = {parent_expr};")
        sql.append(f"  if jsonb_typeof({var}->'{o.key}') = 'object' then")
        sql.append(f"    declare {v2} jsonb := {var}->'{o.key}'; begin")
        sql.append(f"    insert into {o.table} ({cols}) values ({vals});")
        sql += ['  ' + l for l in save_children(o.children, o.ones, parent_expr, v2, depth + 1)]
        sql.append("    end;")
        sql.append("  end if;")
    for s in scalars:
        sql.append(f"  delete from {s.table} where parent_id = {parent_expr};")
        sql.append(f"  insert into {s.table} (parent_id, position, {s.col}) select {parent_expr}, ord, v from jsonb_array_elements_text(case when jsonb_typeof({var}->'{s.key}') = 'array' then {var}->'{s.key}' else '[]'::jsonb end) with ordinality e(v, ord);")
    return sql

def child_tables(parent_table, children, ones, parent_pk_table):
    ddl = []
    for c in children:
        ddl.append(f"create table {c.table} (\n  parent_id text not null references {parent_pk_table}(id) on delete cascade deferrable initially deferred,\n  position int not null,\n  other_fields jsonb not null default '{{}}',\n" + ',\n'.join(cols_ddl(c.fields)) + f",\n  primary key (parent_id, position)\n);")
        ALL_TABLES.append((c.table, c.comment or f'Rows of {parent_table}.{c.key}'))
    for o in ones:
        ddl.append(f"create table {o.table} (\n  parent_id text primary key references {parent_pk_table}(id) on delete cascade deferrable initially deferred,\n  other_fields jsonb not null default '{{}}',\n" + ',\n'.join(cols_ddl(o.fields)) + "\n);")
        ALL_TABLES.append((o.table, o.comment or f'{parent_table}.{o.key} (one per row)'))
        ddl += child_tables(o.table, o.children, o.ones, parent_pk_table)
    return ddl

# ---------------- schema ----------------
schema = ["-- Tables ERP · PostgreSQL schema (generated by gen_sql.py)", "create extension if not exists pgcrypto;", "create sequence if not exists row_order_seq;"]
helpers = r"""
create or replace function _t(v jsonb) returns text language sql immutable as $$ select case when v is null or jsonb_typeof(v) = 'null' then null when jsonb_typeof(v) = 'string' then v #>> '{}' else v::text end $$;
create or replace function _r(v jsonb) returns text language sql immutable as $$ select nullif(_t(v), '') $$;
create or replace function _n(v jsonb) returns numeric language sql immutable as $$ select case when jsonb_typeof(v) = 'number' then (v #>> '{}')::numeric when jsonb_typeof(v) = 'string' and (v #>> '{}') ~ '^-?[0-9]+(\.[0-9]+)?$' then (v #>> '{}')::numeric else null end $$;
create or replace function _b(v jsonb) returns boolean language sql immutable as $$ select case when jsonb_typeof(v) = 'boolean' then (v #>> '{}')::boolean when jsonb_typeof(v) = 'number' then (v #>> '{}')::numeric <> 0 when jsonb_typeof(v) = 'string' then (v #>> '{}') in ('true','1','yes') else null end $$;
create or replace function _d(v jsonb) returns date language sql immutable as $$ select case when jsonb_typeof(v) = 'string' and (v #>> '{}') ~ '^\d{4}-\d{2}-\d{2}' then left(v #>> '{}', 10)::date when jsonb_typeof(v) = 'number' then (to_timestamp((v #>> '{}')::numeric / 1000) at time zone 'UTC')::date else null end $$;
create or replace function _ms(v jsonb) returns timestamptz language sql immutable as $$ select case when jsonb_typeof(v) = 'number' then to_timestamp((v #>> '{}')::numeric / 1000) when jsonb_typeof(v) = 'string' and (v #>> '{}') ~ '^\d{4}-\d{2}-\d{2}' then (v #>> '{}')::timestamptz else null end $$;
create or replace function _j(v jsonb) returns jsonb language sql immutable as $$ select case when v is null or jsonb_typeof(v) = 'null' then null else v end $$;
"""
schema.append(helpers)
for e in SPEC:
    cols = ['  id text primary key', "  row_order bigint not null default nextval('row_order_seq')", "  other_fields jsonb not null default '{}'"] + cols_ddl(e.fields)
    if e.table == 'users': cols.append('  password_hash text')
    if e.table == 'projects': cols[0] = '  id text primary key'; cols.append('  updated_at timestamptz not null default now()')
    schema.append(f"create table {e.table} (\n" + ',\n'.join(cols) + "\n);")
    ALL_TABLES.append((e.table, e.comment or ''))
    schema += child_tables(e.table, e.children, e.ones, e.table)
    for s in e.scalars:
        schema.append(f"create table {s.table} (\n  parent_id text not null references {e.table}(id) on delete cascade deferrable initially deferred,\n  position int not null,\n  {s.col} text not null,\n  primary key (parent_id, position)\n);")
        ALL_TABLES.append((s.table, s.comment or f'{e.table}.{s.key}'))
schema.append("create unique index projects_code_key on projects(code) where code is not null and code <> '';")
schema.append("create table app_settings (key text primary key, value jsonb not null);")
ALL_TABLES.append(('app_settings', 'Company settings: policy (notice period, deposit %, target margin…) and pricing (cost per m², monthly overheads).'))
schema.append("create table sessions (token text primary key, user_id text not null references users(id) on delete cascade, created_at timestamptz not null default now(), expires_at timestamptz not null);")
schema.append("create table api_write_rules (collection text primary key, table_name text, roles text[] not null, note text);")
ALL_TABLES.append(('api_write_rules', 'Which staff roles may change which data — enforced by api_sync on every save.'))
schema.append("create table api_log (id bigserial primary key, at timestamptz not null default now(), actor text, action text not null, detail jsonb);")
ALL_TABLES.append(('api_log', 'Audit trail of every save through the API (who, what, when).'))
done = set()
for x in FKS:
    pass
# FKs: find owning table per field
def walk_fk(table, fields, children, ones):
    out = []
    for x in fields:
        if x.fk: out.append((table, x.col, x.fk))
    for c in children: out += walk_fk(c.table, c.fields, c.children, c.ones)
    for o in ones: out += walk_fk(o.table, o.fields, o.children, o.ones)
    return out
fk_list = []
for e in SPEC: fk_list += walk_fk(e.table, e.fields, e.children, e.ones)
for (tb, col, tgt) in fk_list:
    schema.append(f"alter table {tb} add constraint {tb}_{col}_fk foreign key ({col}) references {tgt}(id) on delete set null deferrable initially deferred;")
    schema.append(f"create index on {tb} ({col});")
for tb, cm in ALL_TABLES:
    if cm: schema.append(f"comment on table {tb} is {sqlq(cm) if False else chr(39) + cm.replace(chr(39), chr(39)*2) + chr(39)};")
for tb, _ in ALL_TABLES + [('sessions', '')]:
    schema.append(f"alter table {tb} enable row level security;")
rules = ',\n'.join(f"  ('{c}', {('null' if c == '_settings' else repr(next(e.table for e in SPEC if e.coll == c)))}, array[{', '.join(repr(r) for r in roles)}]::text[], null)" for c, roles in WRITE_RULES.items())
schema.append(f"insert into api_write_rules (collection, table_name, roles, note) values\n{rules};")
schema.append("update api_write_rules set note = 'Stage changes: an admin; Leads & Kickoff (New Lead → Kickoff → Appointment Fee, or Rejected); Finance (Appointment Fee → Designer Meeting, and → Quotation); a designer with the Approve-events grant (→ Event Approved / Rejected / Quotation).' where collection = 'projects';")
schema.append("""-- Data-validity checks (the database refuses nonsense even if a client sends it)
alter table projects add constraint projects_stage_valid check (stage in ('new_lead','kickoff','fee','designer_meeting','venue_visit','quotation','approved','won','closed','rejected','lost','cancelled'));
alter table payments add constraint payments_amount_nonnegative check (amount is null or amount >= 0);
alter table expenses add constraint expenses_amount_nonnegative check (amount is null or amount >= 0);""")
schema.append("update api_write_rules set note = 'Company settings (policy and pricing).' where collection = '_settings';")

# ---------------- API functions ----------------
api = ["-- Tables ERP · API functions (generated by gen_sql.py). All run as SECURITY DEFINER; tables are closed to direct access (RLS)."]
# save functions
for e in SPEC:
    keys = topkeys(e.fields, e.children, e.ones, e.scalars) + (['password'] if e.table == 'users' else [])
    cols = ['id', 'other_fields'] + [x.col for x in e.fields]
    vals = ["o->>'id'", f"o - array[{', '.join(repr(k) for k in keys)}]::text[]"] + [wexpr(x) for x in e.fields]
    upd = ', '.join(f'{c} = excluded.{c}' for c in cols[1:]) + (', updated_at = now()' if e.table == 'projects' else '')
    body = [f"create or replace function _save_{e.table}(o jsonb) returns void language plpgsql as $$", "begin",
            "  if coalesce(o->>'id', '') = '' then raise exception 'Every % needs an id', " + repr(e.coll) + "; end if;",
            f"  insert into {e.table} ({', '.join(cols)}) values ({', '.join(vals)}) on conflict (id) do update set {upd};"]
    if e.table == 'users':
        body.append("  if coalesce(o->>'password', '') <> '' then update users set password_hash = crypt(o->>'password', gen_salt('bf')) where id = o->>'id'; end if;")
    body += save_children(e.children, e.ones, "(o->>'id')", 'o', 1, e.scalars)
    body += ["end $$;"]
    api.append('\n'.join(body))
# bootstrap
parts = []
for e in SPEC:
    parts.append(f"'{e.coll}', (select coalesce(jsonb_agg({build_obj(e.fields, 't', e.children, e.ones, 't.id', e.scalars)} order by t.row_order), '[]'::jsonb) from {e.table} t)")
chunks = [parts[i:i + 40] for i in range(0, len(parts), 40)]
api.append("create or replace function _data() returns jsonb language sql stable as $$ select " + ' || '.join('jsonb_build_object(' + ', '.join(ch) + ')' for ch in chunks) +
           " || coalesce((select jsonb_object_agg(key, value) from app_settings), '{}'::jsonb) $$;")
# collection map + apply
cases = '\n'.join(f"      when '{e.coll}' then perform _save_{e.table}(v_item);" for e in SPEC)
dels = '\n'.join(f"      when '{e.coll}' then delete from {e.table} where id = v_id;" for e in SPEC)
api.append(f"""create or replace function _apply(p jsonb) returns jsonb language plpgsql as $$
declare v_coll text; v_item jsonb; v_id text; v_n int := 0; v_key text;
begin
  for v_coll in select jsonb_object_keys(coalesce(p->'upserts', '{{}}'::jsonb)) loop
    for v_item in select * from jsonb_array_elements(p->'upserts'->v_coll) loop
      case v_coll
{cases}
      else raise exception 'Unknown collection %', v_coll;
      end case; v_n := v_n + 1;
    end loop;
  end loop;
  for v_coll in select jsonb_object_keys(coalesce(p->'deletes', '{{}}'::jsonb)) loop
    for v_id in select * from jsonb_array_elements_text(p->'deletes'->v_coll) loop
      case v_coll
{dels}
      else raise exception 'Unknown collection %', v_coll;
      end case; v_n := v_n + 1;
    end loop;
  end loop;
  foreach v_key in array array{SETTINGS_KEYS!r}::text[] loop
    if p ? v_key then insert into app_settings(key, value) values (v_key, p->v_key) on conflict (key) do update set value = excluded.value; v_n := v_n + 1; end if;
  end loop;
  return jsonb_build_object('changed', v_n);
end $$;""".replace("array['config', 'pricing', 'meta', 'calendarBlocks', 'repairs']", "array['config','pricing','meta','calendarBlocks','repairs']"))

api.append('create or replace function _wipe() returns void language plpgsql as $$ begin truncate ' + ', '.join(e.table for e in SPEC) + ' cascade; delete from app_settings; end $$;')
api.append(open(os.path.join(os.path.dirname(__file__), 'api_handwritten.sql')).read())
os.makedirs('sql', exist_ok=True)
open(os.path.join(os.path.dirname(__file__), '..', '01_schema.sql'), 'w').write('\n\n'.join(schema) + '\n')
open(os.path.join(os.path.dirname(__file__), '..', '02_api.sql'), 'w').write('\n\n'.join(api) + '\n')
print('tables:', len(ALL_TABLES) + 1, 'fks:', len(fk_list))
