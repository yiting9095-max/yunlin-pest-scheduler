create table if not exists public.monthly_schedules (month text primary key, scheduled jsonb not null default '[]'::jsonb, pending jsonb not null default '[]'::jsonb, updated_at timestamptz not null default now());
alter table public.monthly_schedules enable row level security;
revoke all on public.monthly_schedules from anon, authenticated;
