-- Lead engine database. Safe to run again: it creates what is missing and replaces the functions.
-- Rule of the house: a step first claims its work here, then acts. So a crash can delay a message, but not lose or repeat a lead.
create schema if not exists crm;
set search_path = crm;

create table if not exists leads (
  id            bigint generated always as identity primary key,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  source        text not null check (source in ('web_form','meta_ads','email')),
  external_id   text not null,                       -- form id, Meta lead id or email Message-ID
  name          text not null default '',
  email         text not null default '',
  phone         text not null default '',
  message       text not null default '',
  whatsapp_ok   boolean not null default false,      -- the person agreed to WhatsApp messages
  status        text not null default 'new' check (status in
                ('new','working','contacted','replied','review','spam','opted_out','finished','won','lost')),
  tries         int not null default 0,
  claimed_until timestamptz,
  facts         jsonb,                               -- what the AI read in the message
  score         int,
  grade         text,
  reasons       text[],
  reply_subject text,
  reply_body    text,
  first_reply_at timestamptz,
  replied_at    timestamptz,
  next_step     int not null default 0,
  next_at       timestamptz,
  crm_synced_at timestamptz,
  ai_cost_usd   numeric(10,6) not null default 0,
  unique (source, external_id)
);
create index if not exists leads_email on leads (lower(email));
create index if not exists leads_todo on leads (status, next_at);

create table if not exists messages (
  id         bigint generated always as identity primary key,
  lead_id    bigint not null references leads on delete cascade,
  created_at timestamptz not null default now(),
  direction  text not null check (direction in ('in','out')),
  channel    text not null check (channel in ('email','whatsapp')),
  step       int,                                    -- 0 = first reply, 1.. = follow-ups
  external_id text,
  subject    text not null default '',
  body       text not null default '',
  state      text not null default 'sent' check (state in ('sending','sent','failed','received'))
);
create unique index if not exists one_message_per_step on messages (lead_id, step) where direction = 'out';
create unique index if not exists one_copy_of_incoming on messages (external_id) where direction = 'in';

create table if not exists steps (                   -- the follow-up plan, edit the rows to change it
  step int primary key, wait interval not null, channel text not null check (channel in ('email','whatsapp')),
  subject text not null default '', body text not null);
insert into steps values
 (1, '2 days', 'email', 'Re: your request', E'Hi {name},\n\nJust checking that my last email reached you. Is there anything you would like to ask before you decide?\n\n{signature}'),
 (2, '3 days', 'whatsapp', '', 'lead_follow_up'),
 (3, '5 days', 'email', 'Should I close your request?', E'Hi {name},\n\nI have not heard from you, so I will close your request for now. If you still need help, just reply to this email and I will pick it up again.\n\n{signature}')
on conflict do nothing;

create or replace function touch() returns trigger language plpgsql as $$
begin new.updated_at := clock_timestamp(); return new; end $$;
drop trigger if exists touch on leads;
create trigger touch before update of name,email,phone,message,status,score,grade,first_reply_at,replied_at on leads
  for each row execute function touch();

-- Save a lead from any source. The same lead sent twice gives the same row.
-- A person who writes again within a day is not answered twice: the new text joins the open lead.
create or replace function save_lead(p jsonb) returns table (id bigint, is_new boolean) language plpgsql set search_path = crm as $$
declare v_id bigint; v_email text := lower(trim(coalesce(p->>'email','')));
        v_ext text := coalesce(nullif(p->>'external_id',''), gen_random_uuid()::text);
begin
  perform pg_advisory_xact_lock(hashtext(coalesce(nullif(v_email,''), v_ext)));
  select l.id into v_id from leads l where l.source = p->>'source' and l.external_id = v_ext;
  if found then return query select v_id, false; return; end if;
  if v_email <> '' then
    select l.id into v_id from leads l where lower(l.email) = v_email and l.created_at > now() - interval '1 day'
      and l.status in ('new','working','contacted') order by l.id desc limit 1;
    if found then
      update leads l set message = left(l.message || E'\n\n' || coalesce(p->>'message',''), 8000) where l.id = v_id;
      return query select v_id, false; return;
    end if;
  end if;
  insert into leads (source, external_id, name, email, phone, message, whatsapp_ok)
  values (p->>'source', v_ext, left(trim(coalesce(p->>'name','')),120), left(v_email,200),
          left(trim(coalesce(p->>'phone','')),40), left(trim(coalesce(p->>'message','')),8000),
          coalesce((p->>'whatsapp_ok')::boolean, false))
  returning leads.id into v_id;
  return query select v_id, true;
end $$;

-- True when today's leads have already cost this much. No limit given = never.
create or replace function over_budget(p_budget numeric) returns boolean language sql stable set search_path = crm as $$
  select coalesce((select sum(ai_cost_usd) from leads where created_at >= date_trunc('day', now())) >= p_budget, false);
$$;

-- Give out new leads, and leads whose last try died half way. Nobody else gets the same row.
create or replace function claim_new(p_limit int default 5, p_budget numeric default null) returns setof leads language sql set search_path = crm as $$
  update leads set status = 'working', tries = tries + 1, claimed_until = now() + interval '3 minutes'
  where id in (select id from leads where (status = 'new' or (status = 'working' and claimed_until < now())) and tries < 4
                 and not over_budget(p_budget)
               order by id limit p_limit for update skip locked)
  returning *;
$$;

-- Leads that failed four times need a person, and so do leads that come after the daily AI budget is spent. Returns them once.
create or replace function give_up(p_budget numeric default null) returns setof leads language sql set search_path = crm as $$
  update leads set status = 'review', next_at = null,
    reasons = array[case when tries >= 4 then 'Automatic handling failed 4 times' else 'The daily AI budget is spent' end]
  where (status in ('new','working','contacted') and tries >= 4 and coalesce(claimed_until, now()) <= now())
     or (status = 'new' and over_budget(p_budget)) returning *;
$$;

-- The score is plain arithmetic, so the same facts always give the same number and anyone can check it.
create or replace function score_facts(f jsonb, p_phone text default '') returns table (score int, grade text, reasons text[])
language plpgsql immutable set search_path = crm as $$
declare s int := 0; r text[] := '{}';
begin
  if f->>'kind' is distinct from 'lead' then return query select 0, 'none', array['Not a sales request']; return; end if;
  case f->>'service_fit' when 'yes' then s := s+35; r := r || '+35 we offer this'::text;
    when 'partly' then s := s+15; r := r || '+15 we offer a part of this'::text; else r := r || '+0 we do not offer this'::text; end case;
  case f->>'timing' when 'now' then s := s+25; r := r || '+25 wants to start now'::text;
    when 'this_month' then s := s+15; r := r || '+15 wants to start this month'::text;
    when 'later' then s := s+5; r := r || '+5 wants to start later'::text; else null; end case;
  case f->>'budget_fit' when 'enough' then s := s+20; r := r || '+20 budget fits'::text;
    when 'too_low' then s := s-15; r := r || '-15 budget is too low'::text; else null; end case;
  if f->>'decision_maker' = 'yes' then s := s+10; r := r || '+10 decides alone'::text; end if;
  if f->>'in_area' = 'yes' then s := s+5; r := r || '+5 in our area'::text;
    elsif f->>'in_area' = 'no' then s := s-30; r := r || '-30 outside our area'::text; end if;
  if p_phone <> '' then s := s+5; r := r || '+5 left a phone number'::text; end if;
  s := greatest(0, least(100, s));
  return query select s, case when s >= 70 then 'hot' when s >= 40 then 'warm' else 'cold' end, r;
end $$;

-- Save what the AI found. Returns the lead with its score; send_reply says whether an email should go out.
create or replace function save_result(p_id bigint, f jsonb, p_subject text, p_body text, p_cost numeric)
returns table (id bigint, name text, email text, phone text, message text, source text, score int, grade text, reasons text[],
               status text, reply_subject text, reply_body text, send_reply boolean) language plpgsql set search_path = crm as $$
#variable_conflict use_column
declare v_score int; v_grade text; v_reasons text[]; v_phone text;
begin
  select l.phone into v_phone from leads l where l.id = p_id;
  select * into v_score, v_grade, v_reasons from score_facts(f, v_phone);
  update leads l set facts = f, score = v_score, grade = v_grade, reasons = v_reasons, reply_subject = p_subject, reply_body = p_body,
    ai_cost_usd = l.ai_cost_usd + p_cost,
    status = case when f->>'kind' = 'spam' then 'spam'
                  when f->>'kind' <> 'lead' or l.email = '' or coalesce(p_body,'') = '' then 'review' else 'working' end
  where l.id = p_id and l.status = 'working';
  return query select l.id, l.name, l.email, l.phone, l.message, l.source, l.score, l.grade, l.reasons, l.status, l.reply_subject, l.reply_body,
    l.status = 'working' from leads l where l.id = p_id;
end $$;

-- Book a place for one outgoing message. No row back = it was sent or started before, so do not send.
create or replace function start_message(p_lead bigint, p_step int, p_channel text, p_subject text, p_body text)
returns table (message_id bigint) language plpgsql set search_path = crm as $$
begin
  return query insert into messages (lead_id, direction, channel, step, subject, body, state)
  select p_lead, 'out', p_channel, p_step, coalesce(p_subject,''), coalesce(p_body,''), 'sending'
  where exists (select 1 from leads where leads.id = p_lead and leads.status in ('working','contacted'))
  on conflict (lead_id, step) where direction = 'out'
    do update set state = 'sending', created_at = now() where messages.state = 'failed'
  returning messages.id;
end $$;

-- After sending: plan the next follow-up, or finish the chain.
create or replace function message_sent(p_message bigint) returns void language plpgsql set search_path = crm as $$
declare m messages; n steps;
begin
  update messages set state = 'sent' where id = p_message returning * into m;
  select * into n from steps where step > m.step order by step limit 1;
  update leads set status = case when status in ('working','contacted') then (case when n.step is null then 'finished' else 'contacted' end) else status end,
    first_reply_at = coalesce(first_reply_at, now()), next_step = coalesce(n.step, 0),
    next_at = case when n.step is null then null else now() + n.wait end, tries = 0, claimed_until = null
  where id = m.lead_id;
end $$;

create or replace function message_failed(p_message bigint) returns void language sql set search_path = crm as $$
  update messages set state = 'failed' where id = p_message;
  update leads set claimed_until = now() + interval '2 minutes', tries = tries + (status = 'contacted')::int,
    next_at = case when next_at is null then null else now() + interval '30 minutes' end
  where id = (select lead_id from messages where id = p_message);
$$;

-- Follow-ups that are due. Only in working hours of the business, only while the person is silent.
create or replace function claim_follow_ups(p_tz text default 'America/Chicago', p_from int default 9, p_to int default 18, p_days int default 5, p_limit int default 10)
returns table (message_id bigint, lead_id bigint, step int, channel text, name text, email text, phone text, subject text, body text)
language plpgsql set search_path = crm as $$
declare l leads; s steps; m bigint; local_now timestamp := now() at time zone p_tz; ch text;
begin
  if extract(isodow from local_now) > p_days or extract(hour from local_now) < p_from or extract(hour from local_now) >= p_to then return; end if;
  for l in select * from leads where leads.status = 'contacted' and leads.tries < 4 and leads.next_at <= now() order by leads.next_at limit p_limit for update skip locked loop
    select * into s from steps where steps.step = l.next_step;
    if s.step is null then update leads set status = 'finished', next_at = null where leads.id = l.id; continue; end if;
    if s.channel = 'whatsapp' and not (l.whatsapp_ok and l.phone <> '') then   -- no permission for WhatsApp: skip this step
      select * into s from steps where steps.step > l.next_step and steps.channel = 'email' order by steps.step limit 1;
      if s.step is null then update leads set status = 'finished', next_at = null where leads.id = l.id;
      else update leads set next_step = s.step, next_at = now() + s.wait where leads.id = l.id; end if;
      continue;
    end if;
    select sm.message_id into m from start_message(l.id, s.step, s.channel, s.subject, s.body) sm;
    -- m is empty when an earlier try died while sending. We cannot know if it went out, so we do not repeat it.
    update leads set next_at = now() + interval '1 hour', tries = tries + (m is null)::int where leads.id = l.id;
    if m is null then continue; end if;
    return query select m, l.id, s.step, s.channel, coalesce(nullif(split_part(l.name,' ',1),''),'there'), l.email, l.phone, s.subject, s.body;
  end loop;
end $$;

-- Something arrived from a person. Stops the follow-ups for every open lead of that person.
-- Returns what it was: 'reply', 'opt_out', 'auto_reply', 'repeat' or 'unknown' (= maybe a new lead).
create or replace function incoming(p jsonb) returns table (what text, lead_id bigint, name text, body text) language plpgsql set search_path = crm as $$
declare l leads; v_body text := left(coalesce(p->>'body',''), 8000); v_from text := lower(trim(coalesce(p->>'from','')));
        v_top text; v_what text;
begin
  if exists (select 1 from messages m where m.external_id = p->>'external_id' and m.direction = 'in')
     or exists (select 1 from leads x where x.source = 'email' and x.external_id = p->>'external_id') then
    return query select 'repeat', null::bigint, null::text, null::text; return; end if;
  select * into l from leads x where (p->>'channel' = 'email' and lower(x.email) = v_from)
      or (p->>'channel' = 'whatsapp' and x.phone <> '' and right(regexp_replace(x.phone,'\D','','g'),9) = right(regexp_replace(v_from,'\D','','g'),9))
    order by x.first_reply_at is null, x.id desc limit 1;
  if coalesce((p->>'auto')::boolean, false) then return query select 'auto_reply', l.id, l.name, v_body; return; end if;
  if l.id is null then return query select 'unknown', null::bigint, null::text, v_body; return; end if;
  v_top := trim(regexp_replace(v_body, E'(\\n>|\\nOn .{5,200}wrote:|\\n-{2,}).*$', '', 's'));   -- drop the quoted old email
  v_what := case when v_top ~* '^\W*(stop|unsubscribe|remove me|opt.?out)\y' or v_top ~* '\y(unsubscribe|stop (emailing|writing|messaging)|do not contact|don.?t contact)\y'
            then 'opt_out' else 'reply' end;
  insert into messages (lead_id, direction, channel, external_id, subject, body, state)
    values (l.id, 'in', p->>'channel', p->>'external_id', coalesce(p->>'subject',''), v_body, 'received');
  update leads x set status = case when v_what = 'opt_out' then 'opted_out' else 'replied' end, next_at = null,
    replied_at = coalesce(x.replied_at, now())
  where x.status in ('new','working','contacted','finished','replied','review')
    and (x.id = l.id or (l.email <> '' and lower(x.email) = lower(l.email)));
  return query select v_what, l.id, l.name, v_top;
end $$;

-- Rows that changed since the last copy to the Google Sheet.
create or replace view to_sync as
  select id, to_char(created_at,'YYYY-MM-DD HH24:MI') as created, source, name, email, phone, status, score, grade,
    array_to_string(reasons, ', ') as reasons, facts->>'need' as need, left(message, 500) as message,
    extract(epoch from first_reply_at - created_at)::int as reply_seconds,
    updated_at::text as version      -- as text: n8n would round a timestamp to milliseconds
  from leads where crm_synced_at is null or crm_synced_at < updated_at order by id limit 50;

create or replace function weekly_stats(p_until timestamptz default now()) returns jsonb language sql stable set search_path = crm as $$
  with w as (select *, created_at > p_until - interval '7 days' as this_week from leads
             where created_at > p_until - interval '14 days' and created_at <= p_until and status <> 'spam'), t as (select * from w where this_week)
  select jsonb_build_object(
    'leads', (select count(*) from t), 'leads_last_week', (select count(*) from w where not this_week),
    'by_source', (select coalesce(jsonb_object_agg(source, n),'{}') from (select source, count(*) n from t group by 1) x),
    'by_grade', (select coalesce(jsonb_object_agg(grade, n),'{}') from (select coalesce(grade,'none') grade, count(*) n from t group by 1) x),
    'answered', (select count(*) from t where first_reply_at is not null),
    'median_reply_seconds', (select percentile_cont(.5) within group (order by extract(epoch from first_reply_at - created_at))::int from t where first_reply_at is not null),
    'customers_replied', (select count(*) from t where replied_at is not null),
    'waiting_for_you', (select count(*) from leads where status in ('replied','review')),
    'won', (select count(*) from leads where status = 'won' and updated_at > p_until - interval '7 days'),
    'ai_cost_usd', (select coalesce(round(sum(ai_cost_usd),4),0) from t),
    'top_needs', (select coalesce(jsonb_agg(need),'[]') from (select facts->>'need' need from t where facts->>'need' <> '' order by score desc nulls last limit 8) x));
$$;
