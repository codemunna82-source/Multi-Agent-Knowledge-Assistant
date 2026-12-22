import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.models import (
    AuditLog,
    Issue,
    IssueUpdate,
    Location,
    Post,
)
from app.db.models.enums import IssueCategory, LocationLevel


def _loc(db, level, name, parent=None, code=None):
    loc = Location(level=level, name_en=name, parent_id=parent.id if parent else None, lgd_code=code)
    db.add(loc)
    db.flush()
    path = f"{parent_path(db, parent)}.{loc.id.hex}" if parent else loc.id.hex
    db.execute(sa.text("update locations set path = cast(:p as ltree) where id = :i"), {"p": path, "i": loc.id})
    return loc


def parent_path(db, parent):
    return db.execute(sa.text("select path::text from locations where id=:i"), {"i": parent.id}).scalar_one()


def test_extensions_present(db):
    names = {r[0] for r in db.execute(sa.text("select extname from pg_extension"))}
    assert {"postgis", "vector", "ltree", "pg_trgm", "citext"} <= names


def test_location_subtree_query_with_ltree(db):
    state = _loc(db, LocationLevel.state, "Jharkhand", code="20")
    dist = _loc(db, LocationLevel.district, "Koderma", state, code="364")
    village = _loc(db, LocationLevel.village, "Markacho", dist, code="1")
    other = _loc(db, LocationLevel.state, "Bihar", code="10")
    ids = {
        r[0]
        for r in db.execute(
            sa.text("select id from locations where path <@ (select path from locations where id=:d)"), {"d": dist.id}
        )
    }
    assert ids == {dist.id, village.id}
    assert other.id not in ids


def test_location_lgd_code_unique_per_level(db):
    _loc(db, LocationLevel.state, "A", code="99")
    with pytest.raises(IntegrityError), db.begin_nested():
        _loc(db, LocationLevel.state, "B", code="99")


def test_location_level_check_constraint(db):
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(sa.text("insert into locations (level, name_en) values ('planet', 'x')"))


def test_postgis_point_in_polygon(db):
    db.execute(
        sa.text(
            "insert into locations (level, name_en, geom) values ('village','sq',"
            "ST_Multi(ST_GeomFromText('POLYGON((70 20,71 20,71 21,70 21,70 20))',4326)))"
        )
    )
    n = db.execute(
        sa.text("select count(*) from locations where ST_Contains(geom, ST_SetSRID(ST_MakePoint(70.5,20.5),4326))")
    ).scalar_one()
    assert n == 1


def test_duplicate_like_repost_follow_rejected(db, make_user):
    u = make_user()
    p = Post(author_id=u.id, body="hello")
    db.add(p)
    db.flush()
    args = {"u": u.id, "p": p.id}
    for table in ("likes", "reposts", "bookmarks"):
        db.execute(sa.text(f"insert into {table} (user_id, post_id) values (:u, :p)"), args)
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(sa.text(f"insert into {table} (user_id, post_id) values (:u, :p)"), args)
    ins = "insert into follows (user_id, target_type, target_id) values (:u, 'user', :t)"
    db.execute(sa.text(ins), {"u": u.id, "t": u.id})
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(sa.text(ins), {"u": u.id, "t": u.id})


def test_issue_vector_similarity_and_status_default(db, make_user):
    u = make_user()
    posts = []
    for i, vec in enumerate(([1.0] + [0.0] * 1023, [0.9, 0.1] + [0.0] * 1022, [0.0, 0.0, 1.0] + [0.0] * 1021)):
        p = Post(author_id=u.id, body=f"issue {i}", kind="issue")
        db.add(p)
        db.flush()
        db.add(Issue(post_id=p.id, title=f"t{i}", category=IssueCategory.roads, embedding=vec))
        posts.append(p)
    db.flush()
    rows = db.execute(
        sa.text("select post_id from issues order by embedding <=> cast(:q as vector) limit 2"),
        {"q": "[" + ",".join(["1"] + ["0"] * 1023) + "]"},
    ).all()
    assert [r[0] for r in rows] == [posts[0].id, posts[1].id]
    assert db.execute(sa.text("select status from issues limit 1")).scalar_one() == "newly_reported"


def test_audit_log_and_issue_updates_are_append_only(db, make_user):
    u = make_user()
    a = AuditLog(actor_id=u.id, action="test")
    db.add(a)
    db.flush()
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(sa.text("delete from audit_logs where id=:i"), {"i": a.id})
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(sa.text("update audit_logs set action='x' where id=:i"), {"i": a.id})
    p = Post(author_id=u.id, body="b", kind="issue")
    db.add(p)
    db.flush()
    db.add(Issue(post_id=p.id, title="t", category=IssueCategory.water_supply))
    db.flush()
    up = IssueUpdate(issue_id=p.id, author_id=u.id, body="update")
    db.add(up)
    db.flush()
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(sa.text("update issue_updates set body='edited' where id=:i"), {"i": up.id})


def test_office_requires_a_jurisdiction(db):
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(sa.text("insert into offices (title, kind, level) values ('MP','elected','national')"))


def test_social_publish_cannot_be_confirmed_by_default(db, make_user):
    u = make_user()
    db.execute(
        sa.text("insert into social_publish_jobs (user_id, platform, preview_text, idempotency_key) values (:u,'x','hi','k1')"),
        {"u": u.id},
    )
    row = db.execute(sa.text("select state, confirmed_at from social_publish_jobs where idempotency_key='k1'")).one()
    assert row.state == "draft" and row.confirmed_at is None
