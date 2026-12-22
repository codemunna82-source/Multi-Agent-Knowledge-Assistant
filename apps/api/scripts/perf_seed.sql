\timing off
set synchronous_commit = off;
-- 30 states x 20 districts x 10 blocks
create temp table cty as select id, path from locations where level='country';
insert into locations (id, parent_id, level, lgd_code, name_en, state_id, district_id, block_id, path)
select s.id, (select id from cty), 'state', 'P-S'||g, 'State '||g, s.id, null, null, (select path from cty)||replace(s.id::text,'-','')::ltree
from (select gen_random_uuid() id, g from generate_series(1,30) g) s;
update locations set state_id = id where lgd_code like 'P-S%';
create temp table dist as
select gen_random_uuid() id, st.id sid, st.path spath, st.lgd_code slc, g from locations st cross join generate_series(1,20) g where st.lgd_code like 'P-S%';
insert into locations (id, parent_id, level, lgd_code, name_en, state_id, district_id, path)
select id, sid, 'district', 'P-D'||slc||'-'||g, 'District '||slc||'-'||g, sid, id, spath||replace(id::text,'-','')::ltree from dist;
create temp table blks as
select gen_random_uuid() id, d.id did, d.sid, p.path dpath, x g from dist d join locations p on p.id=d.id cross join generate_series(1,10) x;
insert into locations (id, parent_id, level, lgd_code, name_en, state_id, district_id, block_id, path)
select id, did, 'block', 'P-B'||substr(replace(id::text,'-',''),1,15), 'Block '||g, sid, did, id, dpath||replace(id::text,'-','')::ltree from blks;
create temp table blk as select row_number() over () rn, id, state_id, district_id from locations where lgd_code like 'P-B%';
create index on blk(rn);
-- 20k users with profiles
insert into users (id, phone_e164, created_at, last_seen_at)
select gen_random_uuid(), '+91'||(7000000000+g)::text, now() - random()*200 * interval '1 day', now() - random()*20 * interval '1 day' from generate_series(1,20000) g;
create temp table usr as select row_number() over () rn, id from users where phone_e164 like '+917%';
create index on usr(rn);
insert into user_profiles (user_id, username, display_name, home_location_id, state_id, district_id, block_id)
select u.id, 'perf'||u.rn, 'Perf '||u.rn, b.id, b.state_id, b.district_id, b.id from usr u join blk b on b.rn = 1 + (u.rn % (select count(*) from blk));
-- 200k posts, skewed toward 200 hot blocks
insert into posts (id, author_id, kind, body, location_id, state_id, district_id, block_id, created_at, like_count)
select gen_random_uuid(), u.id, case when g % 5 = 0 then 'issue' else 'post' end, 'Synthetic post number '||g||' about water road power school', b.id, b.state_id, b.district_id, b.id, now() - random()*60 * interval '1 day', (random()*20)::int
from generate_series(1,200000) g
join usr u on u.rn = 1 + (g::bigint * 7919 % 20000)
join blk b on b.rn = 1 + case when g % 3 = 0 then (g % 200) else (g::bigint * 104729 % 6000) end;
insert into issues (post_id, title, category, status)
select id, 'Synthetic issue '||substr(body, 24, 12)||' '||row_number() over (), (array['roads','water_supply','electricity','garbage_sanitation','education'])[1 + (random()*4)::int], 'newly_reported' from posts where kind='issue';
-- engagement
insert into likes (user_id, post_id, created_at)
select distinct on (u.id, p.id) u.id, p.id, now() - random()*48 * interval '1 hour'
from (select id, row_number() over () r from posts) p join usr u on u.rn = 1 + ((p.r * 31 + (random()*5)::int) % 20000) where p.r % 2 = 0 limit 200000;
insert into engagement_events (user_id, target_post_id, event_type, state_id, district_id, block_id, created_at)
select l.user_id, l.post_id, 'like', p.state_id, p.district_id, p.block_id, l.created_at from likes l join posts p on p.id = l.post_id;
insert into follows (user_id, target_type, target_id)
select u.id, 'user', u2.id from usr u join usr u2 on u2.rn = 1 + ((u.rn * 13 + 1) % 20000) union
select u.id, 'user', u2.id from usr u join usr u2 on u2.rn = 1 + ((u.rn * 29 + 7) % 20000) union
select u.id, 'user', u2.id from usr u join usr u2 on u2.rn = 1 + ((u.rn * 37 + 11) % 20000);
analyze;
select (select count(*) from posts) posts, (select count(*) from issues) issues, (select count(*) from likes) likes, (select count(*) from users) users, (select count(*) from locations) locs;
