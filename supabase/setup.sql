create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    school_name text not null check (char_length(trim(school_name)) between 1 and 120),
    school_logo_path text not null,
    updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

revoke all on table public.profiles from anon;
grant select, insert, update on table public.profiles to authenticated;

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
