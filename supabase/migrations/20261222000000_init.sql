-- Sponsor Jobs: each person's own data, protected by row-level security.
-- Accounts themselves live in Supabase Auth (auth.users). Deleting an account deletes every row here.
-- The jobs are not in these tables: the updater uploads a snapshot of them to Storage (bucket "snapshots").

create table public.profiles (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  data jsonb not null,                 -- name, cv, visa, goal, extra_skills, skills
  updated text not null,
  constraint profile_size check (octet_length(data::text) < 200000)
);

create table public.visits (           -- for "new since your last visit"
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  last_seen timestamptz,
  prev_seen timestamptz
);

create table public.applications (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  job_id text not null check (length(job_id) <= 200),
  data jsonb not null,                 -- title, company, url, place, stage, note, history
  stage text not null check (stage in ('saved', 'applied', 'interview', 'offer', 'rejected')),
  updated text not null,
  primary key (user_id, job_id),
  constraint application_size check (octet_length(data::text) < 20000)
);

create table public.alerts (           -- saved searches
  id text primary key check (length(id) <= 40),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  label text not null check (length(label) <= 120),
  filters jsonb not null check (octet_length(filters::text) < 5000),
  created text not null
);
create index alerts_user on public.alerts(user_id);

create table public.notifications (
  id text primary key check (length(id) <= 40),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  at text not null,
  data jsonb not null check (octet_length(data::text) < 20000),
  read boolean not null default false
);
create index notes_user on public.notifications(user_id, at desc);

create table public.chats (
  id text not null check (id ~ '^[a-z0-9]{4,24}$'),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (length(title) <= 100),
  data jsonb not null,                 -- messages (with the job results shown) and the active filters
  updated double precision not null,   -- milliseconds, as the page counts them
  primary key (user_id, id),
  constraint chat_size check (octet_length(data::text) < 1600000)
);
create index chats_user on public.chats(user_id, updated desc);

-- ---------------------------------------------------------------- row-level security
-- Signed-in people can read and change their own rows only. Nobody else can read anything.
do $$
declare t text;
begin
  foreach t in array array['profiles', 'visits', 'applications', 'alerts', 'notifications', 'chats'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('alter table public.%I force row level security', t);
    execute format('create policy "own rows: read" on public.%I for select to authenticated using ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: add" on public.%I for insert to authenticated with check ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: change" on public.%I for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: delete" on public.%I for delete to authenticated using ((select auth.uid()) = user_id)', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
  end loop;
end $$;
-- Notifications are written by the updater only; people may mark theirs read or delete them.
drop policy "own rows: add" on public.notifications;

-- ---------------------------------------------------------------- per-person caps (also enforced in the app)
create function public.enforce_cap() returns trigger language plpgsql security definer set search_path = '' as $$
declare n int; cap int := tg_argv[0]::int;
begin
  -- an upsert of a row that already exists isn't a new row
  if tg_table_name = 'applications' then
    if exists (select 1 from public.applications where user_id = new.user_id and job_id = new.job_id) then return new; end if;
  end if;
  execute format('select count(*) from public.%I where user_id = $1', tg_table_name) into n using new.user_id;
  if n >= cap then raise exception 'limit reached: % rows in %', cap, tg_table_name using errcode = 'P0001'; end if;
  return new;
end $$;
create trigger cap_alerts before insert on public.alerts for each row execute function public.enforce_cap('30');
create trigger cap_applications before insert on public.applications for each row execute function public.enforce_cap('1000');

-- Keep only the newest 60 notifications and 50 chats per person.
create function public.trim_rows() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_table_name = 'notifications' then
    delete from public.notifications where user_id = new.user_id and id not in
      (select id from public.notifications where user_id = new.user_id order by at desc limit 60);
  else
    delete from public.chats where user_id = new.user_id and id not in
      (select id from public.chats where user_id = new.user_id order by updated desc limit 50);
  end if;
  return null;
end $$;
create trigger trim_notifications after insert on public.notifications for each row execute function public.trim_rows();
create trigger trim_chats after insert or update on public.chats for each row execute function public.trim_rows();

-- ---------------------------------------------------------------- visits
-- A gap of 30 minutes starts a new visit. Returns when the previous visit started (null on the first).
create function public.touch_visit() returns timestamptz language plpgsql security invoker set search_path = '' as $$
declare v public.visits;
begin
  select * into v from public.visits where user_id = auth.uid();
  if not found then
    insert into public.visits (user_id, last_seen) values (auth.uid(), now());
    return null;
  end if;
  if v.last_seen < now() - interval '30 minutes' then
    update public.visits set prev_seen = last_seen, last_seen = now() where user_id = auth.uid();
    return v.last_seen;
  end if;
  update public.visits set last_seen = now() where user_id = auth.uid();
  return v.prev_seen;
end $$;
revoke execute on function public.touch_visit() from public, anon;
grant select, insert, update on public.visits to authenticated;
grant execute on function public.touch_visit() to authenticated;

-- ---------------------------------------------------------------- rate limits (used by the server only)
create table public.rate_hits (key text not null, at timestamptz not null default now());
create index rate_hits_key on public.rate_hits(key, at);
alter table public.rate_hits enable row level security;  -- no policies: only the service role can touch it
revoke all on public.rate_hits from anon, authenticated;

create function public.rate_hit(p_key text, p_limit int, p_window_s int) returns boolean
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  delete from public.rate_hits where at < now() - interval '1 day';
  select count(*) into n from public.rate_hits where key = p_key and at > now() - make_interval(secs => p_window_s);
  if n >= p_limit then return false; end if;
  insert into public.rate_hits (key) values (p_key);
  return true;
end $$;
revoke execute on function public.rate_hit(text, int, int) from public, anon, authenticated;
grant execute on function public.rate_hit(text, int, int) to service_role;
revoke execute on function public.enforce_cap() from public, anon, authenticated;
revoke execute on function public.trim_rows() from public, anon, authenticated;

-- ---------------------------------------------------------------- job snapshots (private; server and updater only)
insert into storage.buckets (id, name, public, file_size_limit)
values ('snapshots', 'snapshots', false, 104857600)
on conflict (id) do nothing;
