import re
import secrets

import httpx
import pytest
from sqlalchemy import select, update

from app import mail
from app.db import Session
from app.models import Challenge, RateLimit, Outbox, User, now
from app.workflow import submit
from test_workflow import sign_in, post_form


@pytest.fixture
def sent(client, monkeypatch):
    messages = []
    def fake(url, **kw):
        assert url == "https://api.brevo.com/v3/smtp/email"
        messages.append(kw["json"])
        return httpx.Response(201, json={"messageIds": ["mock"]})
    monkeypatch.setattr(mail.httpx, "post", fake)
    monkeypatch.setattr(mail, "SECRET", secrets.token_hex(32))
    monkeypatch.setenv("BREVO_API_KEY", "mock")
    monkeypatch.setenv("EMAIL_ENABLED", "1")
    monkeypatch.setenv("EMAIL_DAILY_LIMIT", "300")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "demo@example.org")
    monkeypatch.setenv("APP_BASE_URL", "https://trusted.example.org")
    with Session() as s:
        s.execute(update(Outbox).values(state="cancelled"))
        s.commit()
    return messages


def signup(client, name):
    data = {"email": name+"@example.org", "password": "Example-sample-123!", "name": "<Test Citizen>"}
    res = client.post("/api/register", json=data)
    assert res.status_code == 201
    return data, res.json()


def test_recovery(client, sent):
    data, profile = signup(client, "recover")
    old = client.post("/api/login", json=data).json()["access_token"]
    address = data["email"]
    responses = [client.post("/api/forgot-password", json={"email": email})
                 for email in (address, "unknown@example.org", "citizen@civictrace.test")]
    assert len({(r.status_code, r.text) for r in responses}) == 1
    assert mail.dispatch_one()
    token = re.search(r"https://trusted.example.org/reset-password#token=(\w+)", sent[0]["textContent"])[1]
    with Session() as s:
        assert token not in str(s.scalar(select(Outbox.context).where(Outbox.kind == "reset")))
        assert s.scalar(select(Challenge.digest).where(Challenge.email == address)) != token
    payload = {"password": "Updated-secret-123", "confirmation": "Updated-secret-123"}
    def reset(value):
        return client.post("/api/reset-password", json={**payload, "token": value})
    assert reset("invalid").status_code == 400
    assert reset(token).status_code == 200
    assert reset(token).status_code == 400
    assert client.get("/api/me", headers={"Authorization": "Bearer "+old}).status_code == 401
    assert client.post("/api/login", json=data).status_code == 401
    assert client.post("/api/login", json={**data, **payload}).status_code == 200
    assert mail.dispatch_one() and "password changed" in sent[1]["subject"]
    assert client.post("/api/forgot-password", json=data).status_code == 200
    assert mail.dispatch_one()
    expired = re.search(r"#token=(\w+)", sent[-1]["textContent"])[1]
    with Session() as s:
        s.execute(update(Challenge).where(Challenge.email == address).values(expires=now()-1))
        s.commit()
    assert reset(expired).status_code == 400
    assert client.post("/api/forgot-password", json=data).status_code == 200
    assert client.post("/api/forgot-password", json=data).status_code == 429


def test_otp(client, sent, monkeypatch):
    monkeypatch.setenv("EMAIL_VERIFICATION_ENABLED", "1")
    data, entry = signup(client, "verify")
    assert "access_token" not in entry
    assert client.post("/api/login", json=data).status_code == 401
    assert mail.dispatch_one()
    ticket = entry["ticket"]
    code = re.search(r"Verification code: (\d{6})", sent[-1]["textContent"])[1]
    def verify(value, challenge=ticket):
        return client.post("/api/verify-email", json={"ticket": challenge, "code": value})
    for i in range(5):
        assert verify("000000" if code != "000000" else "111111").status_code == 400
    assert verify(code).status_code == 400
    assert client.post("/api/resend-code", json=entry).status_code == 429
    with Session() as s:
        s.get(Challenge, ticket).issued -= 61
        s.get(RateLimit, mail.keyed("otp-cooldown:"+data["email"])).expires -= 61
        s.commit()
    new = client.post("/api/resend-code", json=entry).json()["ticket"]
    assert verify(code).status_code == 400
    assert mail.dispatch_one()
    code = re.search(r"Verification code: (\d{6})", sent[-1]["textContent"])[1]
    assert verify(code, new).json()["access_token"]
    assert verify(code, new).status_code == 400
    assert mail.dispatch_one()
    assert "Welcome to CivicTrace" in sent[-1]["subject"]
    assert "<Test Citizen>" not in sent[-1]["htmlContent"]
    assert not mail.dispatch_one()
    data, entry = signup(client, "expired")
    assert mail.dispatch_one()
    with Session() as s:
        row = s.get(Challenge, entry["ticket"])
        row.expires = now()-1
        s.commit()
    assert verify(re.search(r"Verification code: (\d{6})", sent[-1]["textContent"])[1], row.id).status_code == 400


def test_mail_quota_reserves_security_capacity(client, monkeypatch):
    monkeypatch.setenv("EMAIL_DAILY_LIMIT", "10")
    with Session() as session:
        for _ in range(9):
            assert mail.reserve(session, 2)
        assert not mail.reserve(session, 1)
        assert mail.reserve(session, 0)
        assert not mail.reserve(session, 0)
        assert not mail.reserve(session, 2)


def test_retry_and_limit(client, sent, monkeypatch):
    data, profile = signup(client, "retry")
    monkeypatch.setenv("EMAIL_DAILY_LIMIT", "0")
    assert mail.dispatch_one() and not sent
    with Session() as s:
        row = s.scalar(select(Outbox).where(Outbox.user_id == profile["id"]))
        assert row.result == "daily limit" and row.state == "retrying"
        row.due = now()
        s.commit()
    monkeypatch.setenv("EMAIL_DAILY_LIMIT", "5")
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("mock timeout")
    monkeypatch.setattr(mail.httpx, "post", timeout)
    assert mail.dispatch_one()
    with Session() as s:
        item = s.get(Outbox, row.id)
        assert item.state == "retrying" and item.attempts == 1 and item.due > now()


def test_privacy_and_progress(client):
    citizen, officer, other = [sign_in(client, r) for r in ("citizen", "officer", "sanitation")]
    path = "/api/complaints/1"
    def action(role, kind, message):
        return post_form(client, path+"/actions", role, {"action":kind, "reason":message})
    assert action(other, "progress", "wrong").status_code == 404
    assert action(citizen, "progress", "wrong").status_code == 403
    assert action(officer, "progress", "Site inspection completed").json()["state"] == "Assigned"
    assert action(officer, "note", "staff only detail").status_code == 200
    detail = client.get(path, headers=citizen)
    assert "Site inspection completed" in detail.text and "staff only detail" not in detail.text
    assert "staff only detail" in client.get(path, headers=officer).text
    url = "/api/notifications"
    feed = client.get(url+"?category=updates&size=1", headers=citizen).json()
    item = feed["items"][0]
    assert not item["read"] and "progress" in item["message"]
    assert client.patch(url+"?notification_id="+str(item["id"]),headers=other).json()["updated"] == 0
    assert client.patch(url+"?notification_id="+str(item["id"]),headers=citizen).json()["updated"] == 1
    prefs = "/api/email-preferences"
    assert client.put(prefs, json={"progress":False}, headers=citizen).status_code == 200
    assert not client.get(prefs,headers=citizen).json()["preferences"]["progress"]
    assert client.put(prefs, json={"reset":False}, headers=citizen).status_code == 422


def test_reports(client):
    citizen, other, supervisor = [sign_in(client, r) for r in ("citizen","sanitation","supervisor")]
    def report(role, number, kind="acknowledgement"):
        return client.get(f"/api/complaints/{number}/reports/{kind}", headers=role)
    assert report(other, 1).status_code == 404
    assert report(citizen, 1, "resolution").status_code == 409
    for role, number, kind in [(citizen,1,"acknowledgement"),(citizen,100,"resolution"),(supervisor,55,"resolution")]:
        res = report(role,number,kind)
        assert res.content.startswith(b"%PDF-") and "no-store" in res.headers["cache-control"]


def test_targeted_outbox(client, sent):
    with Session() as s:
        people = [User(name="Mail user", role=r, department_id=1 if r=="officer" else None,
                       email=f"person{i}@example.org",password="inert") for i,r in enumerate(
                           ["citizen","officer","officer","admin","supervisor"])]
        s.add_all(people)
        s.flush()
        from app.workflow import audit, notify
        row = submit(s,people[0],dict(title="Street report",description="Road damage",address="Demo",
                     ward="Pune",priority="Routine",category_id=1),{})
        row.officer_id=people[1].id
        event=audit(s,row,"reassign",people[4])
        notify(s,row,event)
        key=f"audit-{event.id}"
        mail.workflow_mail(s,row,[people[1].id],key,"reassign",event.id)
        s.flush()
        entries=s.scalars(select(Outbox).where(Outbox.kind=="reassign", Outbox.state=="queued")).all()
        assert sorted(x.user_id for x in entries)==[people[0].id,people[1].id]
        assert not any(x.kind=="reset" for x in entries)
        assert "Open Assigned Complaint" in mail.prepare(s,next(x for x in entries if x.user_id==people[1].id))["textContent"]
        row.officer_id=people[2].id
        assert mail.prepare(s,next(x for x in entries if x.user_id==people[1].id)) is None
        s.rollback()


def test_worker_wakes_after_commit(client, sent):
    import asyncio

    async def wait_for_worker():
        task = asyncio.create_task(mail.worker())
        try:
            for _ in range(100):
                if mail.wake is not None:
                    break
                await asyncio.sleep(.01)
            await asyncio.sleep(.1)
            await asyncio.to_thread(signup, client, "worker")
            for _ in range(100):
                if sent:
                    break
                await asyncio.sleep(.05)
            assert len(sent) == 1
            assert sent[0]["messageVersions"][0]["to"] == [{"email": "worker@example.org"}]
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    asyncio.run(wait_for_worker())


def test_notifications_unaffected_by_optional_mail_failure(client, sent, monkeypatch):
    from app.workflow import audit, notify
    from app.models import Complaint, Notification

    def broken(*args, **kwargs):
        raise RuntimeError("mock outbox failure")
    monkeypatch.setattr(mail, "enqueue", broken)
    with Session() as s:
        row = s.get(Complaint, 1)
        event = audit(s, row, "progress", s.get(User, row.officer_id), "Inspection scheduled")
        notify(s, row, event)
        s.flush()
        assert s.scalar(select(Notification.id).where(Notification.user_id == row.citizen_id,
                        Notification.event_key == f"audit-{event.id}"))
        s.rollback()

def test_verified_proofgate_mail_lifecycle(client,sent,clean_case):
    from test_workflow import sample
    credentials,_=signup(client,"proofgate")
    user=client.post("/api/login",json=credentials).json()
    citizen={"Authorization":"Bearer "+user["access_token"]}
    officer=sign_in(client,"officer")
    data=dict(title="Large road pothole",description="Deep pothole in the road near the school.",
              address="Market Road",ward="Kothrud",category_id=1)
    rejected=post_form(client,"/api/complaints",citizen,data,sample("pizza"))
    assert rejected.status_code==422
    with Session() as s:
        assert not s.scalar(select(Outbox.id).where(Outbox.kind=="assigned", Outbox.state=="queued"))
    row=post_form(client,"/api/complaints",citizen,data,sample("pothole")).json()
    path=f"/api/complaints/{row['id']}"
    assert post_form(client,path+"/actions",officer,dict(action="resolution",work="Road repaved",
        reason="Inspected the asphalt"),sample("road1")).status_code==200
    assert post_form(client,path+"/actions",citizen,{"action":"accept"}).status_code==200
    with Session() as s:
        types=s.scalars(select(Outbox.kind).where(Outbox.state=="queued")).all()
        assert all(types.count(event)==1 for event in ("assigned","resolution","accept"))
    assert client.get(path+"/reports/resolution",headers=citizen).content.startswith(b"%PDF")
    assert sent==[]
