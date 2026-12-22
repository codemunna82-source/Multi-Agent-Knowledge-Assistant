import io

import pytest
from PIL import Image

from app.modules.media import processing
from tests import helpers
from tests.conftest import new_phone_user, upload_media


# ---------- processing (pure) ----------
def test_jpeg_is_reencoded_and_exif_gps_removed():
    src = helpers.jpeg()
    assert Image.open(io.BytesIO(src)).getexif().get(0x8825), "fixture must contain GPS"
    out = processing.inspect(src, "image/jpeg")
    assert out.status == "clean" and out.exif_stripped
    cleaned = Image.open(io.BytesIO(out.data))
    assert not cleaned.getexif() and not cleaned.info.get("exif")
    assert b"SecretCameraMaker" not in out.data
    assert (out.width, out.height) == (64, 48)


def test_large_images_are_downscaled():
    out = processing.inspect(helpers.jpeg(size=(4000, 3000), exif_gps=False), "image/jpeg")
    assert out.status == "clean" and max(out.width, out.height) == processing.MAX_EDGE


def test_png_and_mp4_accepted():
    assert processing.inspect(helpers.png(), "image/png").status == "clean"
    assert processing.inspect(helpers.MP4, "video/mp4").status == "clean"


@pytest.mark.parametrize(
    ("data", "mime", "reason"),
    [
        (helpers.EXE, "image/jpeg", "content_does_not_match_type"),  # executable renamed .jpg
        (helpers.jpeg(), "image/png", "content_does_not_match_type"),  # lying about the type
        (helpers.SVG, "image/svg+xml", "type_not_allowed"),  # script-carrying format
        (b"<html><script>1</script></html>", "text/html", "type_not_allowed"),
        (b"", "image/jpeg", "empty_file"),
        (b"\xff\xd8\xff" + b"garbage" * 20, "image/jpeg", "corrupt_image"),
        (helpers.jpeg() + b"\x00" * (processing.MAX_IMAGE_BYTES + 1), "image/jpeg", "too_large"),
    ],
)
def test_bad_files_are_rejected(data, mime, reason):
    out = processing.inspect(data, mime)
    assert out.status == "rejected" and out.reason == reason and out.data is None


def test_malware_signature_is_flagged_even_inside_a_valid_looking_file():
    out = processing.inspect(helpers.jpeg(exif_gps=False) + helpers.EICAR, "image/jpeg")
    assert out.status == "infected" and out.data is None


def test_decompression_bomb_is_rejected():
    bomb = helpers.huge_png(7000)
    assert len(bomb) < 1_000_000  # small upload ...
    out = processing.inspect(bomb, "image/png")  # ... that would need ~49M pixels of memory
    assert out.status == "rejected" and out.reason == "image_too_large_pixels"


def test_jpeg_with_appended_payload_is_cleaned():
    out = processing.inspect(helpers.jpeg(exif_gps=False) + b"<?php system($_GET['c']); ?>", "image/jpeg")
    assert out.status == "clean" and b"<?php" not in out.data


# ---------- API flow ----------
async def test_full_upload_flow_serves_only_sanitised_copy(client, sms):
    u = await new_phone_user(client, sms)
    m = await upload_media(client, u["headers"], helpers.jpeg())
    assert m["status"] == "clean" and m["url"].endswith("/file") and (m["width"], m["height"]) == (64, 48)
    got = await client.get(m["url"], headers=u["headers"])
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert got.headers["x-content-type-options"] == "nosniff" and "sandbox" in got.headers["content-security-policy"]
    assert not Image.open(io.BytesIO(got.content)).getexif()


async def test_unattached_media_is_private_to_its_owner(client, sms):
    owner = await new_phone_user(client, sms)
    other = await new_phone_user(client, sms)
    m = await upload_media(client, owner["headers"], helpers.jpeg())
    assert (await client.get(m["url"])).status_code == 404  # anonymous
    assert (await client.get(m["url"], headers=other["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/media/{m['id']}", headers=other["headers"])).status_code == 404


async def test_rejected_and_infected_files_never_get_a_url(client, sms):
    u = await new_phone_user(client, sms)
    bad = await upload_media(client, u["headers"], helpers.EXE, "image/jpeg")
    assert bad["status"] == "rejected" and bad["url"] is None and bad["reject_reason"] == "content_does_not_match_type"
    virus = await upload_media(client, u["headers"], helpers.jpeg(exif_gps=False) + helpers.EICAR)
    assert virus["status"] == "infected" and virus["url"] is None
    assert (await client.get(f"/api/v1/media/{virus['id']}/file", headers=u["headers"])).status_code == 404


async def test_upload_requires_auth_and_valid_declaration(client, sms):
    assert (await client.post("/api/v1/media/uploads", json={"mime_type": "image/jpeg", "size_bytes": 10})).status_code == 401
    u = await new_phone_user(client, sms)
    for body in (
        {"mime_type": "application/x-msdownload", "size_bytes": 10},
        {"mime_type": "image/svg+xml", "size_bytes": 10},
        {"mime_type": "image/jpeg", "size_bytes": 0},
        {"mime_type": "image/jpeg", "size_bytes": 50 * 1024 * 1024},
    ):
        r = await client.post("/api/v1/media/uploads", json=body, headers=u["headers"])
        assert r.status_code == 422, body


async def test_body_larger_than_declared_is_cut_off(client, sms):
    u = await new_phone_user(client, sms)
    r = await client.post("/api/v1/media/uploads", json={"mime_type": "image/jpeg", "size_bytes": 100}, headers=u["headers"])
    up = r.json()
    big = await client.put(up["upload_url"], content=b"\xff\xd8\xff" + b"0" * 5000, headers=u["headers"])
    assert big.status_code == 413


async def test_cannot_upload_into_or_complete_someone_elses_slot(client, sms):
    a = await new_phone_user(client, sms)
    b = await new_phone_user(client, sms)
    up = (
        await client.post("/api/v1/media/uploads", json={"mime_type": "image/jpeg", "size_bytes": 500}, headers=a["headers"])
    ).json()
    assert (await client.put(up["upload_url"], content=helpers.jpeg(), headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/v1/media/{up['id']}/complete", headers=b["headers"])).status_code == 404


async def test_complete_without_upload_and_double_upload(client, sms):
    u = await new_phone_user(client, sms)
    up = (
        await client.post("/api/v1/media/uploads", json={"mime_type": "image/jpeg", "size_bytes": 500}, headers=u["headers"])
    ).json()
    assert (await client.post(f"/api/v1/media/{up['id']}/complete", headers=u["headers"])).status_code == 409
    m = await upload_media(client, u["headers"], helpers.jpeg())
    again = await client.put(f"/api/v1/media/{m['id']}/content", content=helpers.jpeg(), headers=u["headers"])
    assert again.status_code == 409
    # completing twice is idempotent
    assert (await client.post(f"/api/v1/media/{m['id']}/complete", headers=u["headers"])).json()["status"] == "clean"
