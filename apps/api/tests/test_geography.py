import shutil

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.modules.geography.importer import ImportError_, import_hierarchy
from tests.conftest import FIXTURES

HEADER = "level,lgd_code,parent_level,parent_lgd_code,name_en,name_hi,local_label\n"


# ---------- importer ----------
def test_import_is_idempotent_and_builds_paths(engine, geo_data):
    with Session(engine) as s:
        again = import_hierarchy(s, FIXTURES / "hierarchy.csv")
        assert (again.created, again.updated, again.errors) == (0, 0, [])
        assert again.unchanged == 11
        depth = s.execute(sa.text("select nlevel(path) from locations where lgd_code='T-JH-KOD-V1'")).scalar_one()
        assert depth == 8  # country > state > division > district > subdivision > block > local_body > village
        v = s.execute(sa.text("select state_id, district_id, block_id from locations where lgd_code='T-JH-KOD-V1'")).one()
        assert [str(x) for x in v] == [geo_data["T-JH"], geo_data["T-JH-KOD"], geo_data["T-JH-KOD-B1"]]


def test_import_updates_changed_names_only(engine, geo_data, tmp_path):
    f = tmp_path / "h.csv"
    f.write_text(HEADER + "state,T-BR,country,T-IN,Bihar (renamed),बिहार,\n", encoding="utf-8")
    with Session(engine) as s:
        r = import_hierarchy(s, f)
        assert (r.created, r.updated) == (0, 1)
        r = import_hierarchy(s, FIXTURES / "hierarchy.csv")  # restore
        assert r.updated == 1


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        ("planet,X1,country,T-IN,Mars,,", "unknown level"),
        ("village,T-NEW,state,T-NOPE,Orphan,,", "not found"),
        ("district,T-NEW,village,T-JH-KOD-V1,Backwards,,", "cannot sit under"),
        ("state,,country,T-IN,No code,,", "required"),
        ("state,T-NEW,,,No parent,,", "only the country row"),
    ],
)
def test_import_rejects_bad_rows_and_changes_nothing(engine, geo_data, tmp_path, row, fragment):
    f = tmp_path / "bad.csv"
    f.write_text(HEADER + row + "\n", encoding="utf-8")
    with Session(engine) as s:
        before = s.execute(sa.text("select count(*) from locations")).scalar_one()
        r = import_hierarchy(s, f)
        assert r.errors and fragment in r.errors[0]
        assert s.execute(sa.text("select count(*) from locations")).scalar_one() == before


def test_import_dry_run_rolls_back(engine, geo_data, tmp_path):
    f = tmp_path / "new.csv"
    f.write_text(HEADER + "state,T-DRY,country,T-IN,Dryland,,\n", encoding="utf-8")
    with Session(engine) as s:
        r = import_hierarchy(s, f, dry_run=True)
        assert r.created == 1
        assert s.execute(sa.text("select count(*) from locations where lgd_code='T-DRY'")).scalar_one() == 0


def test_import_rejects_wrong_header(engine, tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("a,b,c\n1,2,3\n")
    with Session(engine) as s, pytest.raises(ImportError_, match="header"):
        import_hierarchy(s, f)
    shutil.rmtree(tmp_path, ignore_errors=True)


# ---------- API ----------
async def test_states_are_sorted(client, geo_data):
    r = await client.get("/api/v1/geo/states")
    names = [x["name_en"] for x in r.json() if x["lgd_code"].startswith("T-")]
    assert names == ["Bihar", "Jharkhand"]


async def test_detail_returns_ancestors_root_first(client, geo_data):
    r = await client.get(f"/api/v1/geo/{geo_data['T-JH-KOD-B1']}")
    body = r.json()
    assert [a["name_en"] for a in body["ancestors"]] == ["India", "Jharkhand", "North Chotanagpur", "Koderma", "Koderma Sadar"]
    assert body["local_label"] == "Prakhand" and body["has_children"] is True and body["name_hi"] == "मरकच्चो"
    leaf = (await client.get(f"/api/v1/geo/{geo_data['T-JH-KOD-V1']}")).json()
    assert leaf["has_children"] is False


async def test_states_can_skip_levels(client, geo_data):
    """Bihar's district has a block directly under it; Jharkhand's goes through subdivision. Both are valid."""
    kids = (await client.get(f"/api/v1/geo/{geo_data['T-BR-PAT']}/children")).json()["items"]
    assert [(k["level"], k["name_en"]) for k in kids] == [("block", "Phulwari")]


async def test_children_pagination_walks_every_item_once(client, geo_data):
    seen, cursor = [], None
    while True:
        url = f"/api/v1/geo/{geo_data['T-IN']}/children?limit=1" + (f"&cursor={cursor}" if cursor else "")
        page = (await client.get(url)).json()
        seen += [i["name_en"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == ["Bihar", "Jharkhand"]
    assert (await client.get(f"/api/v1/geo/{geo_data['T-IN']}/children?cursor=garbage")).status_code == 400


async def test_unknown_location_is_404(client, geo_data):
    for url in ("/api/v1/geo/00000000-0000-0000-0000-000000000000", "/api/v1/geo/00000000-0000-0000-0000-000000000000/children"):
        assert (await client.get(url)).status_code == 404


async def test_search_matches_english_and_hindi_with_ranking(client, geo_data):
    r = (await client.get("/api/v1/geo/search?q=marka")).json()
    assert {x["name_en"] for x in r if x["lgd_code"].startswith("T-")} == {"Markacho", "Markacho Village"}
    assert r[0]["name_en"] == "Markacho"  # shorter / closer match first
    hi = (await client.get("/api/v1/geo/search", params={"q": "कोडरमा"})).json()
    assert "Koderma" in {x["name_en"] for x in hi}


async def test_search_filters_level_and_scope(client, geo_data):
    blocks = (await client.get("/api/v1/geo/search?q=phul&level=block")).json()
    assert [b["name_en"] for b in blocks] == ["Phulwari"]
    inside_jh = (await client.get(f"/api/v1/geo/search?q=phul&within={geo_data['T-JH']}")).json()
    assert inside_jh == []


async def test_search_treats_wildcards_literally_and_enforces_min_length(client, geo_data):
    assert (await client.get("/api/v1/geo/search?q=%25%25")).json() == []
    assert (await client.get("/api/v1/geo/search?q=a")).status_code == 422


async def test_resolve_point_returns_deepest_containing_area(client, geo_data):
    inside_block = (await client.get("/api/v1/geo/resolve?lat=24.5&lng=85.6")).json()
    assert inside_block["name_en"] == "Markacho" and inside_block["level"] == "block"
    district_only = (await client.get("/api/v1/geo/resolve?lat=24.35&lng=85.35")).json()
    assert district_only["name_en"] == "Koderma" and district_only["level"] == "district"
    assert (await client.get("/api/v1/geo/resolve?lat=10&lng=75")).status_code == 404
    assert (await client.get("/api/v1/geo/resolve?lat=51.5&lng=-0.12")).status_code == 422
