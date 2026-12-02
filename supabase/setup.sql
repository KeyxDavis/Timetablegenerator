create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    school_name text not null check (char_length(trim(school_name)) between 1 and 120),
    school_logo_path text not null,
    updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

revoke all on table public.profiles from anon;
grant select, insert, update on table public.profiles to authenticated;
grant all on table public.profiles to service_role;

drop policy if exists "Users can read their own school profile" on public.profiles;
create policy "Users can read their own school profile"
    on public.profiles for select
    to authenticated
    using ((select auth.uid()) = id);

drop policy if exists "Users can create their own school profile" on public.profiles;
create policy "Users can create their own school profile"
    on public.profiles for insert
    to authenticated
    with check ((select auth.uid()) = id);

drop policy if exists "Users can update their own school profile" on public.profiles;
create policy "Users can update their own school profile"
    on public.profiles for update
    to authenticated
    using ((select auth.uid()) = id)
    with check ((select auth.uid()) = id);

create table if not exists public.school_access (
    user_id uuid primary key references public.profiles (id) on delete cascade,
    is_blocked boolean not null default false,
    updated_at timestamptz not null default now()
);

alter table public.school_access enable row level security;
revoke all on table public.school_access from anon, authenticated;
grant select on table public.school_access to authenticated;
grant all on table public.school_access to service_role;

drop policy if exists "Users can read their own school access status" on public.school_access;
create policy "Users can read their own school access status"
    on public.school_access for select
    to authenticated
    using ((select auth.uid()) = user_id);

create or replace function public.create_school_access_record()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.school_access (user_id)
    values (new.id)
    on conflict (user_id) do nothing;
    return new;
end;
$$;

revoke all on function public.create_school_access_record() from public, anon, authenticated;
drop trigger if exists create_school_access_after_profile_insert on public.profiles;
create trigger create_school_access_after_profile_insert
    after insert on public.profiles
    for each row execute function public.create_school_access_record();

insert into public.school_access (user_id)
select id from public.profiles
on conflict (user_id) do nothing;

create table if not exists public.subscriptions (
    stripe_subscription_id text primary key,
    stripe_customer_id text not null,
    user_id uuid not null references public.profiles (id) on delete cascade,
    billing_cycle text not null check (billing_cycle in ('monthly', 'yearly')),
    status text not null,
    current_period_end timestamptz,
    updated_at timestamptz not null default now()
);

create index if not exists subscriptions_user_id_idx on public.subscriptions (user_id);
alter table public.subscriptions enable row level security;
revoke all on table public.subscriptions from anon, authenticated;
grant select on table public.subscriptions to authenticated;
grant all on table public.subscriptions to service_role;

drop policy if exists "Users can read their own subscriptions" on public.subscriptions;
create policy "Users can read their own subscriptions"
    on public.subscriptions for select
    to authenticated
    using ((select auth.uid()) = user_id);

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'school-logos',
    'school-logos',
    false,
    2097152,
    array['image/png', 'image/jpeg', 'image/webp']
)
on conflict (id) do update
set public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "Users can read their own school logo" on storage.objects;
create policy "Users can read their own school logo"
    on storage.objects for select
    to authenticated
    using (
        bucket_id = 'school-logos'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can upload their own school logo" on storage.objects;
create policy "Users can upload their own school logo"
    on storage.objects for insert
    to authenticated
    with check (
        bucket_id = 'school-logos'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can update their own school logo" on storage.objects;
create policy "Users can update their own school logo"
    on storage.objects for update
    to authenticated
    using (
        bucket_id = 'school-logos'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    )
    with check (
        bucket_id = 'school-logos'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can delete their own school logo" on storage.objects;
create policy "Users can delete their own school logo"
    on storage.objects for delete
    to authenticated
    using (
        bucket_id = 'school-logos'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );
