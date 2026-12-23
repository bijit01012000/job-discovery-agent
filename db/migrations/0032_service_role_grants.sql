-- 0032_service_role_grants.sql -- let the server-side key use every table.
--
-- Newer Supabase projects no longer grant API roles access to tables created
-- in `public`, so on a fresh project the pipeline and the dashboard (both use
-- the service key) were refused on every table 0001-0025 created. Older
-- projects had these grants already; repeating them changes nothing.
--
-- anon and authenticated get nothing: this project has no browser client. The
-- views need the explicit revoke because they do not apply row level security.
-- Guarded because CI replays every migration onto vanilla Postgres.

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant usage on schema public to service_role;
    grant select, insert, update, delete on all tables in schema public to service_role;
    grant usage, select on all sequences in schema public to service_role;
    alter default privileges in schema public
      grant select, insert, update, delete on tables to service_role;
    alter default privileges in schema public
      grant usage, select on sequences to service_role;
  end if;
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on all tables in schema public from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on all tables in schema public from authenticated;
  end if;
end $$;
