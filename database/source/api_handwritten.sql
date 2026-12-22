-- ================= sessions & sign-in =================
create or replace function _session_user(p_token text) returns text language sql stable as $$
  select user_id from sessions where token = p_token and expires_at > now()
$$;
create or replace function _user_obj(p_id text) returns jsonb language sql stable as $$
  select u from jsonb_array_elements(_data()->'users') u where u->>'id' = p_id
$$;
create or replace function api_login(p_username text, p_password text) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare v_id text; v_token text;
begin
  -- throttle: 5 failed sign-ins for the same username within one minute lock it for the rest of that minute
  if (select count(*) from api_log where action = 'login_failed' and lower(actor) = lower(trim(p_username)) and at > now() - interval '1 minute') >= 5 then
    raise exception 'TOO_MANY: Too many failed sign-in attempts. Please wait a minute and try again.' using errcode = '53400';
  end if;
  select id into v_id from users where lower(username) = lower(trim(p_username)) and password_hash is not null and password_hash = crypt(p_password, password_hash);
  if v_id is null then
    -- returned, not raised: an exception would roll the log entry back, and failed sign-ins must stay on record
    insert into api_log(actor, action, detail) values (left(trim(p_username), 60), 'login_failed', null);
    return jsonb_build_object('error', 'Incorrect username or password.', 'status', 401);
  end if;
  v_token := encode(gen_random_bytes(24), 'hex');
  insert into sessions(token, user_id, expires_at) values (v_token, v_id, now() + interval '12 hours');
  delete from sessions where expires_at < now();
  insert into api_log(actor, action, detail) values (p_username, 'login', null);
  return jsonb_build_object('token', v_token, 'user', _user_obj(v_id));
end $$;
create or replace function api_logout(p_token text) returns jsonb language sql security definer set search_path = public, extensions as $$
  delete from sessions where token = p_token returning jsonb_build_object('ok', true)
$$;
create or replace function api_me(p_token text) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare v_id text := _session_user(p_token);
begin
  if v_id is null then raise exception 'SIGNED_OUT: Please sign in again.' using errcode = '28000'; end if;
  return jsonb_build_object('user', _user_obj(v_id));
end $$;

-- ================= read =================
-- Signed-in staff get everything. Anyone else (the public customer website) gets only what that site needs:
-- packages, themes, prices, policy, the staff list for the sign-in screen, date availability (id, date, stage only),
-- (closed events also show category, theme, guest count and venue name, as the public Past events page does)
-- and the full record of website bookings with their own customer, quotation, payments, design board and rating.
create or replace function api_bootstrap_for(p_token text) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare d jsonb := _data(); v_t jsonb := jsonb_build_object('serverTime', (round(extract(epoch from now()) * 1000))::bigint); v_ids text[]; v_cust text[];
begin
  if _session_user(p_token) is not null then return d || v_t; end if;
  v_ids := array(select p->>'id' from jsonb_array_elements(d->'projects') p where jsonb_typeof(p->'booking') = 'object');
  v_cust := array(select p->>'customerId' from jsonb_array_elements(d->'projects') p where jsonb_typeof(p->'booking') = 'object');
  return jsonb_build_object('public', true,
    'users', d->'users', 'themes', d->'themes', 'packages', d->'packages', 'config', d->'config', 'pricing', d->'pricing', 'meta', d->'meta', 'calendarBlocks', d->'calendarBlocks',
    'projects', (select coalesce(jsonb_agg(case when p->>'id' = any(v_ids) then p when p->>'stage' = 'closed' then jsonb_build_object('id', p->'id', 'eventDate', p->'eventDate', 'stage', p->'stage', 'categoryId', p->'categoryId', 'themeId', p->'themeId', 'guestCount', p->'guestCount', 'venueName', p->'venueName')
      else jsonb_build_object('id', p->'id', 'eventDate', p->'eventDate', 'stage', p->'stage') end), '[]'::jsonb) from jsonb_array_elements(d->'projects') p),
    'customers', (select coalesce(jsonb_agg(c), '[]'::jsonb) from jsonb_array_elements(d->'customers') c where c->>'id' = any(v_cust)),
    'quotations', (select coalesce(jsonb_agg(c), '[]'::jsonb) from jsonb_array_elements(d->'quotations') c where c->>'projectId' = any(v_ids)),
    'payments', (select coalesce(jsonb_agg(c), '[]'::jsonb) from jsonb_array_elements(d->'payments') c where c->>'projectId' = any(v_ids)),
    'designs', (select coalesce(jsonb_agg(c), '[]'::jsonb) from jsonb_array_elements(d->'designs') c where c->>'projectId' = any(v_ids)),
    'ratings', (select coalesce(jsonb_agg(c), '[]'::jsonb) from jsonb_array_elements(d->'ratings') c where c->>'projectId' = any(v_ids)),
    'suppliers', '[]'::jsonb, 'inventory', '[]'::jsonb, 'resources', '[]'::jsonb, 'standardCosts', '[]'::jsonb, 'chains', '[]'::jsonb, 'productionRequests', '[]'::jsonb,
    'dispatches', '[]'::jsonb, 'stockMovements', '[]'::jsonb, 'expenses', '[]'::jsonb, 'employees', '[]'::jsonb, 'payslips', '[]'::jsonb, 'messages', '[]'::jsonb,
    'notifications', '[]'::jsonb, 'repairs', '[]'::jsonb) || v_t;
end $$;
-- the old, token-less versions stay in place but give nothing away
create or replace function api_bootstrap() returns jsonb language sql stable security definer set search_path = public, extensions as $$ select api_bootstrap_for(null) $$;
create or replace function api_collection_for(p_name text, p_token text) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare d jsonb := _data();
begin
  if _session_user(p_token) is null then raise exception 'SIGNED_OUT: Please sign in again.' using errcode = '28000'; end if;
  if not d ? p_name then raise exception 'NOT_FOUND: No collection called %', p_name using errcode = 'P0002'; end if;
  return d->p_name;
end $$;
create or replace function api_collection(p_name text) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
begin raise exception 'SIGNED_OUT: Please sign in again.' using errcode = '28000'; end $$;

-- ================= write (staff) =================
create or replace function api_sync(p_token text, p_payload jsonb) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare
  v_uid text := _session_user(p_token); v_roles text[]; v_name text; v_coll text; v_allowed text[]; v_item jsonb; v_old text; v_new text; v_title text;
  v_can_approve boolean; v_res jsonb; v_settings boolean := false; v_changes jsonb := '[]'::jsonb;
begin
  if v_uid is null then raise exception 'SIGNED_OUT: Please sign in again.' using errcode = '28000'; end if;
  select array_agg(role), max(u.full_name), bool_or(u.grant_approve_events) into v_roles, v_name, v_can_approve
    from users u left join user_roles r on r.parent_id = u.id where u.id = v_uid;
  -- 1. collection-level permissions
  for v_coll in select jsonb_object_keys(coalesce(p_payload->'upserts', '{}'::jsonb)) union select jsonb_object_keys(coalesce(p_payload->'deletes', '{}'::jsonb)) loop
    select roles into v_allowed from api_write_rules where collection = v_coll;
    if v_allowed is null then raise exception 'FORBIDDEN: Unknown data "%".', v_coll using errcode = '42501'; end if;
    if not (v_roles && v_allowed) then raise exception 'FORBIDDEN: Your role (%) cannot change %.', array_to_string(v_roles, ' + '), v_coll using errcode = '42501'; end if;
  end loop;
  select p_payload ?| array['config','pricing','meta','calendarBlocks','repairs'] into v_settings;
  if v_settings and not (v_roles && array['admin']) then
    if exists (select 1 from app_settings s where p_payload ? s.key and s.key in ('config','pricing') and s.value is distinct from p_payload->s.key) then
      raise exception 'FORBIDDEN: Only an admin can change company settings.' using errcode = '42501';
    end if;
  end if;
  -- 2. pipeline stage rule
  for v_item in select * from jsonb_array_elements(coalesce(p_payload->'upserts'->'projects', '[]'::jsonb)) loop
    select stage, title into v_old, v_title from projects where id = v_item->>'id';
    v_new := v_item->>'stage';
    if v_old is distinct from v_new then
      v_changes := v_changes || jsonb_build_object('project', v_item->>'id', 'from', v_old, 'to', v_new);
      if not ('admin' = any(v_roles)
              or (v_old is not null and 'finance' = any(v_roles) and v_new = 'quotation')
              or (v_old = 'fee' and 'finance' = any(v_roles) and v_new = 'designer_meeting')
              or ('leads' = any(v_roles) and ((v_old = 'new_lead' and v_new in ('kickoff', 'rejected')) or (v_old = 'kickoff' and v_new in ('fee', 'rejected'))))
              or (v_old is not null and 'designer' = any(v_roles) and v_can_approve and v_new in ('approved', 'rejected', 'quotation'))) then
        raise exception 'FORBIDDEN: Your role cannot move "%" to %.', coalesce(v_title, v_item->>'title'), v_new using errcode = '42501';
      end if;
    end if;
  end loop;
  if not (v_roles && array['admin']) and exists (select 1 from jsonb_array_elements(coalesce(p_payload->'deletes'->'projects', '[]'::jsonb))) then
    raise exception 'FORBIDDEN: Only an admin can delete projects.' using errcode = '42501';
  end if;
  -- 3. apply in one transaction (foreign keys are checked at commit)
  v_res := _apply(p_payload);
  insert into api_log(actor, action, detail) values (v_name, 'sync', jsonb_build_object(
    'upserts', (select jsonb_object_agg(k, jsonb_array_length(p_payload->'upserts'->k)) from jsonb_object_keys(coalesce(p_payload->'upserts', '{}'::jsonb)) k),
    'deletes', (select jsonb_object_agg(k, p_payload->'deletes'->k) from jsonb_object_keys(coalesce(p_payload->'deletes', '{}'::jsonb)) k),
    'stageChanges', v_changes));
  return v_res || jsonb_build_object('ok', true);
end $$;

-- ================= write (public customer website) =================
create or replace function api_public_sync(p_payload jsonb) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare v_out jsonb := '{}'::jsonb; v_coll text; v_item jsonb; v_keep jsonb; v_old text; v_res jsonb; v_price numeric;
begin
  if p_payload ? 'deletes' and p_payload->'deletes' <> '{}'::jsonb then raise exception 'FORBIDDEN: The website cannot delete data.' using errcode = '42501'; end if;
  for v_coll in select jsonb_object_keys(coalesce(p_payload->'upserts', '{}'::jsonb)) loop
    v_keep := '[]'::jsonb;
    for v_item in select * from jsonb_array_elements(p_payload->'upserts'->v_coll) loop
      case v_coll
        when 'customers', 'designs', 'messages', 'notifications' then
          if v_coll = 'customers' and exists (select 1 from customers where id = v_item->>'id') then continue; end if;
          if v_coll = 'designs' and exists (select 1 from design_boards where id = v_item->>'id') then continue; end if;
          if v_coll = 'messages' and (exists (select 1 from team_messages where id = v_item->>'id') or v_item->>'role' <> 'system') then continue; end if;
          if v_coll = 'notifications' and exists (select 1 from notifications where id = v_item->>'id') then continue; end if;
          v_keep := v_keep || v_item;
        when 'payments' then
          -- payments are made by InstaPay or bank transfer and recorded by finance; the website never records one
          continue;
        when 'ratings' then
          if exists (select 1 from ratings where id = v_item->>'id' or project_id = v_item->>'projectId') then continue; end if;
          if not exists (select 1 from projects where id = v_item->>'projectId' and stage = 'closed') then continue; end if;
          v_keep := v_keep || v_item;
        when 'projects' then
          select stage into v_old from projects where id = v_item->>'id';
          if v_old is null then
            if v_item->>'stage' <> 'new_lead' or jsonb_typeof(v_item->'booking') <> 'object' then raise exception 'FORBIDDEN: Website bookings start as New Lead.' using errcode = '42501'; end if;
            -- two events may share a day, but not a venue
            if coalesce(trim(v_item->'booking'->>'address'), '') <> '' and exists (
                 select 1 from projects pr left join bookings bk on bk.parent_id = pr.id
                 where pr.event_date::text = v_item->>'eventDate' and pr.stage not in ('rejected', 'cancelled', 'lost')
                   and lower(trim(coalesce(bk.address, ''))) = lower(trim(v_item->'booking'->>'address'))) then
              raise exception 'CONFLICT: That venue is already booked for this date. Please choose another date or venue.' using errcode = '23505';
            end if;
            -- the website price must match the theme's rates x the event-type multiplier
            if v_item->'booking' ? 'quotedPrice' and v_item->'booking'->>'quotedPrice' is not null then
              select round((coalesce((v_item->>'guestCount')::numeric, 0) * coalesce(t.price_per_seat, 0)
                          + coalesce((v_item->>'perimeterMetres')::numeric, 0) * coalesce(t.price_per_metre, 0))
                          * coalesce((select (value->'eventFactors'->>(v_item->'booking'->>'eventType'))::numeric from app_settings where key = 'pricing'), 1))
                into v_price from themes t where t.id = v_item->>'themeId';
              if v_price is null or abs(v_price - (v_item->'booking'->>'quotedPrice')::numeric) > 1 then
                raise exception 'BAD_REQUEST: The price does not match our current rates. Please refresh the page and try again.' using errcode = '22023';
              end if;
            end if;
          else
            if not exists (select 1 from bookings where parent_id = v_item->>'id') then raise exception 'FORBIDDEN: The website can only update its own bookings.' using errcode = '42501'; end if;
            if v_old is distinct from v_item->>'stage' then raise exception 'FORBIDDEN: Customers cannot change the booking stage.' using errcode = '42501'; end if;
          end if;
          v_keep := v_keep || v_item;
        when 'quotations' then
          if not exists (select 1 from quotations q join bookings b on b.parent_id = q.project_id where q.id = v_item->>'id' and q.status = 'sent') or v_item->>'status' <> 'accepted' then continue; end if;
          v_keep := v_keep || v_item;
        else raise exception 'FORBIDDEN: The website cannot change %.', v_coll using errcode = '42501';
      end case;
    end loop;
    if jsonb_array_length(v_keep) > 0 then v_out := jsonb_set(v_out, array[v_coll], v_keep); end if;
  end loop;
  v_res := _apply(jsonb_build_object('upserts', v_out));
  insert into api_log(actor, action, detail) values ('website', 'public_sync', (select jsonb_object_agg(k, jsonb_array_length(v_out->k)) from jsonb_object_keys(v_out) k));
  return v_res || jsonb_build_object('ok', true);
end $$;

-- ================= demo data =================
create or replace function _load(p_seed jsonb) returns jsonb language plpgsql as $$
declare v_up jsonb := '{}'::jsonb; v_k text; v_res jsonb;
begin
  for v_k in select jsonb_object_keys(p_seed) loop
    if jsonb_typeof(p_seed->v_k) = 'array' and v_k not in ('calendarBlocks', 'repairs') then v_up := jsonb_set(v_up, array[v_k], p_seed->v_k); end if;
  end loop;
  v_res := _apply(jsonb_build_object('upserts', v_up) || jsonb_build_object('config', p_seed->'config', 'pricing', p_seed->'pricing', 'meta', p_seed->'meta',
           'calendarBlocks', coalesce(p_seed->'calendarBlocks', '[]'::jsonb), 'repairs', coalesce(p_seed->'repairs', '[]'::jsonb)));
  return v_res;
end $$;
create or replace function api_load_seed(p_seed jsonb) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
begin
  if exists (select 1 from users) then raise exception 'FORBIDDEN: The database already has data. Use reset as an admin.' using errcode = '42501'; end if;
  insert into api_log(actor, action, detail) values ('system', 'seed', null);
  return _load(p_seed);
end $$;
create or replace function api_reset(p_token text, p_seed jsonb) returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare v_uid text := _session_user(p_token); v_username text; v_new text; v_token text;
begin
  if v_uid is null then raise exception 'SIGNED_OUT: Please sign in again.' using errcode = '28000'; end if;
  if not exists (select 1 from user_roles where parent_id = v_uid and role = 'admin') then raise exception 'FORBIDDEN: Only an admin can reset the demo data.' using errcode = '42501'; end if;
  if jsonb_typeof(p_seed->'users') <> 'array' or jsonb_array_length(p_seed->'users') = 0 then raise exception 'BAD_REQUEST: The reset data has no users.'; end if;
  select username into v_username from users where id = v_uid;
  perform _wipe();
  perform _load(p_seed);
  select id into v_new from users where username = v_username;
  if v_new is null then select parent_id into v_new from user_roles where role = 'admin' limit 1; end if;
  v_token := encode(gen_random_bytes(24), 'hex');
  insert into sessions(token, user_id, expires_at) values (v_token, v_new, now() + interval '12 hours');
  insert into api_log(actor, action, detail) values (v_username, 'reset', null);
  return jsonb_build_object('ok', true, 'token', v_token, 'user', _user_obj(v_new));
end $$;

-- ================= database browser =================
create or replace function api_db_tables() returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare r record; v_out jsonb := '[]'::jsonb; v_n bigint;
begin
  for r in select c.relname, obj_description(c.oid, 'pg_class') as cm from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public' and c.relkind = 'r' and c.relname <> 'sessions' order by c.relname loop
    execute format('select count(*) from %I', r.relname) into v_n;
    v_out := v_out || jsonb_build_object('table', r.relname, 'comment', r.cm, 'rows', v_n, 'columns', (
      select jsonb_agg(jsonb_build_object('name', a.attname, 'type', format_type(a.atttypid, a.atttypmod), 'nullable', not a.attnotnull,
               'references', (select cf.relname from pg_constraint k join pg_class cf on cf.oid = k.confrelid where k.conrelid = a.attrelid and k.contype = 'f' and a.attnum = any(k.conkey) limit 1),
               'primary', exists (select 1 from pg_constraint k where k.conrelid = a.attrelid and k.contype = 'p' and a.attnum = any(k.conkey))) order by a.attnum)
      from pg_attribute a where a.attrelid = (quote_ident(r.relname))::regclass and a.attnum > 0 and not a.attisdropped and a.attname <> 'password_hash'));
  end loop;
  return v_out;
end $$;
create or replace function api_db_rows(p_table text, p_limit int default 50, p_offset int default 0) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare v_rows jsonb; v_n bigint;
begin
  if p_table = 'sessions' or not exists (select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r' and c.relname = p_table) then
    raise exception 'NOT_FOUND: No table called %', p_table using errcode = 'P0002';
  end if;
  execute format('select count(*) from %I', p_table) into v_n;
  execute format('select coalesce(jsonb_agg(to_jsonb(t) - %L), %L::jsonb) from (select * from %I order by 1 limit %s offset %s) t', 'password_hash', '[]', p_table, least(greatest(p_limit, 1), 500), greatest(p_offset, 0)) into v_rows;
  return jsonb_build_object('table', p_table, 'total', v_n, 'limit', p_limit, 'offset', p_offset, 'rows', v_rows);
end $$;
create or replace function api_health() returns jsonb language sql stable security definer set search_path = public, extensions as $$
  select jsonb_build_object('ok', true, 'database', split_part(version(), ' on ', 1),
    'tables', (select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r'),
    'projects', (select count(*) from projects), 'users', (select count(*) from users), 'lastChange', (select max(at) from api_log where action in ('sync', 'public_sync', 'reset', 'seed')))
$$;
create or replace function api_log_for(p_limit int, p_token text) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
begin
  if not exists (select 1 from user_roles r where r.parent_id = _session_user(p_token) and r.role = 'admin') then raise exception 'FORBIDDEN: Only an admin can read the audit log.' using errcode = '42501'; end if;
  return (select coalesce(jsonb_agg(to_jsonb(l) order by l.id desc), '[]'::jsonb) from (select * from api_log order by id desc limit least(p_limit, 200)) l);
end $$;
create or replace function api_log_recent(p_limit int default 30) returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
begin raise exception 'FORBIDDEN: Only an admin can read the audit log.' using errcode = '42501'; end $$;

-- ================= access: tables closed, only api_* functions callable =================
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on all tables in schema public from anon, authenticated';
    execute 'revoke all on all sequences in schema public from anon, authenticated';
    execute 'revoke execute on all functions in schema public from public, anon, authenticated';
    execute 'grant execute on function api_login(text, text), api_logout(text), api_me(text), api_bootstrap(), api_bootstrap_for(text), api_collection(text), api_collection_for(text, text), api_sync(text, jsonb), api_public_sync(jsonb),
             api_reset(text, jsonb), api_db_tables(), api_db_rows(text, int, int), api_health(), api_log_recent(int), api_log_for(int, text) to anon, authenticated';
  end if;
end $$;
