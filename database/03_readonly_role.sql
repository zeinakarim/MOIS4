-- Read-only database login for reviewers (e.g. the lecturer).
-- Can read every table (except sessions and password hashes). Cannot change anything or call any api_* function.
-- Replace CHANGE_ME with a strong password before running, in the Supabase SQL Editor.
do $$
declare t record; cols text;
begin
  if not exists (select 1 from pg_roles where rolname = 'doctor_readonly') then
    create role doctor_readonly login password 'CHANGE_ME' nosuperuser nocreatedb nocreaterole nobypassrls;
  else
    alter role doctor_readonly with login password 'CHANGE_ME';
  end if;
  alter role doctor_readonly set default_transaction_read_only = on;
  alter role doctor_readonly set statement_timeout = '15s';
  grant usage on schema public to doctor_readonly;
  for t in select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public' and c.relkind = 'r' and c.relname <> 'sessions' loop
    select string_agg(quote_ident(a.attname), ', ' order by a.attnum) into cols from pg_attribute a
      where a.attrelid = ('public.' || quote_ident(t.relname))::regclass and a.attnum > 0 and not a.attisdropped and a.attname <> 'password_hash';
    execute format('grant select (%s) on public.%I to doctor_readonly', cols, t.relname);
    execute format('drop policy if exists doctor_read on public.%I', t.relname);
    execute format('create policy doctor_read on public.%I for select to doctor_readonly using (true)', t.relname);
  end loop;
end $$;
