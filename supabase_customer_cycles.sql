-- 在 Supabase SQL Editor 執行一次，啟用跨月客戶週期資料。
create table if not exists public.customer_cycles (
  customer_key text primary key,
  details jsonb not null default '{}'::jsonb,
  last_completed date
);
-- 此表僅由伺服器端 service_role API 使用；不要將 service_role 金鑰放到前端。
alter table public.customer_cycles enable row level security;
