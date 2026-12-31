from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path

import httpx
from PIL import Image, ImageEnhance, ImageFilter
import pytest
from sqlalchemy import func, select

from app import turnstile, vision
from app.db import Session
from app.models import Audit, Complaint, Evidence, Feedback, Resolution, User, now
from app.seed import illustrative_image
from test_workflow import sign_in, post_form

SAMPLES = Path(__file__).parent / "samples"
ROAD = (SAMPLES / "pothole.jpg").read_bytes()
PORTRAIT = (SAMPLES / "portrait.png").read_bytes()
DATA = {"title": "Broken asphalt", "description": "A deep pothole near the market.",
        "address": "Demo bus stop", "ward": "Kothrud", "category_id": 1}


def encoded(image, fmt="PNG", **kw):
    out = BytesIO()
    image.save(out, fmt, **kw)
    return out.getvalue()


def check(client, headers, blob, category=1):
    return client.post("/api/validate-photo", data={"payload": json.dumps({"text": "Deep pothole in road", "category_id": category})},
                       files={"photo": ("pothole.jpg", blob, "image/jpeg")}, headers=headers)


@pytest.fixture(scope="module")
def citizen(client):
    return sign_in(client, "citizen")


@pytest.mark.parametrize(("blob", "status"), [
    (b"", "REJECTED_INVALID_FILE"), (ROAD[:8000], "REJECTED_INVALID_FILE"),
    (encoded(Image.new("RGB", (400, 400)), "GIF"), "REJECTED_INVALID_FILE"),
    (encoded(Image.new("RGB", (400, 400), "gray")), "REJECTED_LOW_QUALITY"),
    (encoded(Image.new("RGB", (400, 400), "white")), "REJECTED_OVEREXPOSED"),
    (encoded(Image.new("RGB", (400, 400), "#080813")), "REJECTED_TOO_DARK"),
    (encoded(Image.open(BytesIO(ROAD)).filter(ImageFilter.GaussianBlur(6))), "REJECTED_BLURRY"),
    (encoded(Image.new("RGB", (40, 50))), "REJECTED_LOW_RESOLUTION"),
    (PORTRAIT, "REJECTED_IRRELEVANT"),
], ids=["empty","corrupt","gif","blank","bright","dark","blur","tiny","portrait"])
def test_blocked(client, citizen, blob, status):
    response = check(client, citizen, blob)
    assert response.status_code == 422 and response.json()["detail"] == status


def test_context_and_fail_closed(client, citizen, monkeypatch):
    assert check(client, citizen, ROAD).json() == {"status": "ACCEPTED"}
    assert check(client, citizen, ROAD, 2).status_code == 422
    repeated = client.post("/api/validate-photo", headers=citizen, data={"payload":json.dumps(
        {"text":"Deep pothole on road","category_id":1})},files={"photo":("a.jpg",ROAD),"previous":("b.jpg",ROAD)})
    assert repeated.json()["detail"] == "REJECTED_REUSE"
    dim = encoded(ImageEnhance.Brightness(Image.open(BytesIO(ROAD))).enhance(.35), "WEBP")
    assert check(client, citizen, dim).status_code == 200
    with Session() as db:
        def count():
            return db.scalar(select(func.count(Complaint.id)))
        baseline = count()
        fake = dict(DATA, validation="ACCEPTED")
        assert post_form(client, "/api/complaints", citizen, fake, PORTRAIT).status_code == 422
        response = client.post("/api/complaints", headers=citizen, data={"payload": json.dumps(DATA)},
                               files=[("photos", ("a.jpg", ROAD)), ("photos", ("b.jpg", PORTRAIT))])
        assert response.status_code == 422
        monkeypatch.setattr(vision, "scores", lambda _: 1/0)
        assert post_form(client, "/api/complaints", citizen, DATA, ROAD).status_code == 503
        assert count() == baseline


def test_replacement_and_metadata(client, citizen):
    image = Image.open(BytesIO(ROAD))
    exif = Image.Exif()
    exif[315] = "private"
    exif[274] = 6
    photo = encoded(image, "JPEG", exif=exif)
    response = post_form(client, "/api/complaints", citizen, DATA, photo)
    assert response.status_code == 201
    with Session() as db:
        item = db.scalar(select(Evidence).where(Evidence.complaint_id == response.json()["id"]))
        saved = Image.open(BytesIO(item.content))
        assert not saved.getexif() and saved.size == (300, 400)
    assert check(client, citizen, photo).json()["detail"] == "REJECTED_REUSE"
    assert check(client, citizen, encoded(image, "JPEG", quality=90, exif=exif)).json()["detail"] == "REQUIRES_REVIEW"
    assert check(client, citizen, illustrative_image(), 2).status_code == 422


def test_feedback_permissions_and_privacy(client, citizen):
    with Session() as db:
        row = db.scalar(select(Complaint).where(Complaint.seed_key == "pune-v2-063"))
        assert row.state == "Citizen Verified"
        path = f"/api/complaints/{row.id}"
    review = {"rating": 1, "comment": "Private comment never shown to staff", "tags": ["Delayed response"],
              "dimensions": {"quality": 5}}
    url = path + "/feedback"
    before = client.get("/api/public").json()["satisfaction"]
    officer = sign_in(client, "officer")
    assert client.post(url, headers=officer, json=review).status_code == 403
    assert client.post(url, headers=sign_in(client, "pune1"), json=review).status_code == 404
    assert client.post("/api/complaints/1/feedback", headers=citizen, json=review).status_code == 409
    for invalid in [{"rating": 6}, {"rating": True}, {"dimensions":{"quality":0}}, {"tags":["junk"]}, {"comment":"x"*501}]:
        assert client.post(url, headers=citizen, json={**review, **invalid}).status_code == 422
    assert client.post(url, headers=citizen, json=review).status_code == 201
    assert client.post(url, headers=citizen, json=review).status_code == 409
    assert client.patch(url, headers=citizen, json={**review,"rating":4}).status_code == 200
    detail = client.get(path, headers=citizen).json()
    assert detail["state"] == "Citizen Verified" and detail["feedback"]["rating"] == 4
    assert detail["timeline"][-1]["action"] == "feedback_edited"
    assert review["comment"] not in client.get(path, headers=officer).text
    public = client.get("/api/public")
    assert review["comment"] not in public.text
    after = public.json()["satisfaction"]
    assert after["count"] == before["count"] + 1
    assert after["distribution"][3] == before["distribution"][3] + 1
    assert after["satisfied"] == sum(after["distribution"][3:])/after["count"]
    assert after["response"] == after["count"]/after["eligible"]


@pytest.fixture()
def verification(monkeypatch):
    monkeypatch.setenv("TURNSTILE_ENABLED", "1")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "fixture-public")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "fixture-private")
    monkeypatch.setenv("TURNSTILE_HOSTNAME", "civic.example.test")
    reply = {"success": True, "action": "login", "hostname": "civic.example.test",
             "challenge_ts": datetime.now(timezone.utc).isoformat()}
    def siteverify(url, data, **kwargs):
        assert url == turnstile.SITEVERIFY and data["secret"] == "fixture-private"
        return httpx.Response(200, json=reply, request=httpx.Request("POST", url))
    monkeypatch.setattr(turnstile.httpx, "post", siteverify)
    return reply


def test_challenge_actions_and_replay(client, citizen, verification, monkeypatch):
    data = {"email":"citizen@civictrace.test", "password":"CivicTrace2027!"}
    assert "private" not in client.get("/api/config").text
    assert client.post("/api/login",json=data).status_code == 422
    assert client.post("/api/register",json=dict(data,name="Test")).status_code == 422
    assert post_form(client, "/api/complaints", citizen, DATA).status_code == 422
    data["turnstile_token"] = "test-token"
    assert client.post("/api/login",json=data).status_code == 200
    assert client.post("/api/login",json=data).json()["detail"] == "CHALLENGE_EXPIRED"
    data["turnstile_token"] = "fresh"
    verification.update(action="register")
    assert client.post("/api/login",json=data).status_code == 422
    verification.update(action="login",hostname="wrong.test")
    assert client.post("/api/login",json=data).status_code == 422
    verification.update(hostname="civic.example.test",challenge_ts=(datetime.now(timezone.utc)-timedelta(minutes=6)).isoformat())
    assert client.post("/api/login",json=data).json()["detail"] == "CHALLENGE_EXPIRED"
    verification.update(success=False)
    assert client.post("/api/login",json=data).json()["detail"] == "CHALLENGE_FAILED"
    def fail(*a, **kw):
        raise httpx.ReadTimeout("unavailable")
    monkeypatch.setattr(turnstile.httpx, "post", fail)
    assert client.post("/api/login",json=data).status_code == 503


def test_testkeys_refused_in_production(client, verification, monkeypatch):
    monkeypatch.setattr(turnstile, "PRODUCTION", True)
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "1x00000000000000000000AA")
    assert client.get("/api/config").status_code == 503
    monkeypatch.delenv("TURNSTILE_SECRET_KEY")
    assert client.get("/api/config").status_code == 503


def test_registration_and_supervisor_reassignment(client, citizen, clean_case):
    admin, supervisor = sign_in(client, "admin"), sign_in(client, "supervisor")
    data = {"email":"promoted@example.test", "password":"temporary-password", "name":"Neha Roy"}
    account = client.post("/api/register", json=data).json()
    token = client.post("/api/login",json=data).json()["access_token"]
    officer = {"Authorization":"Bearer "+token}
    assert client.patch(f"/api/admin/users/{account['id']}", headers=admin, json={"role":"officer","department_id":1}).status_code == 200
    assert post_form(client, "/api/complaints", citizen, DATA).status_code == 422
    row = post_form(client, "/api/complaints", citizen, DATA, ROAD).json()
    path = f"/api/complaints/{row['id']}/actions"
    assert post_form(client,path,officer,{"action":"start"}).status_code == 403
    assert post_form(client,path,supervisor,{"action":"reassign","officer_id":account["id"],"reason":"Coverage"}).status_code == 200
    assert post_form(client,path,officer,{"action":"start"}).status_code == 200
