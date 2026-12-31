import json

from pathlib import Path

def sample(name):
    return (Path(__file__).parent/"samples"/(name+".jpg")).read_bytes()

PASSWORD = "CivicTrace2027!"

def sign_in(client, role):
    login = client.post("/api/login", json={"email": f"{role}@civictrace.test", "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}

def post_form(client, path, identity, payload, photo=None):
    arguments = {"headers": identity, "data": {"payload": json.dumps(payload)}}
    if photo:
        arguments["files"] = {"photos": ("fixture.png", photo, "image/png")}
    return client.post(path, **arguments)

def test_registration_and_private_routes(client):
    data = {"email": "distinct@example.test", "name": "Test Citizen", "password": "some-password-123"}
    response = client.post("/api/register", json=data)
    assert response.status_code == 201 and response.json()["role"] == "citizen"
    assert client.post("/api/register", json=data).status_code == 409
    assert client.post("/api/login", json={**data, "password": "wrong-password"}).status_code == 401
    token = client.post("/api/login", json=data).json()["access_token"]
    user = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/me", headers=user).json()["name"] == "Test Citizen"
    assert client.get("/api/complaints/1", headers=user).status_code == 404
    assert client.get("/api/evidence/1", headers=user).status_code == 404
    assert client.get("/api/admin", headers=user).status_code == 403
    assert client.get("/api/complaints").status_code == 401

def test_hackathon_workflow(client, clean_case):
    citizen, road, sanitation, supervisor, admin = [sign_in(client, role) for role in (
        "citizen", "officer", "sanitation", "supervisor", "admin"
    )]
    baseline = client.get("/api/public").json()
    catalog = client.get("/api/catalog").json()
    category = next(row for row in catalog["categories"] if row["name"] == "Potholes and roads")
    road_department = next(row for row in catalog["departments"] if row["id"] == category["department_id"])
    sanitation_department = next(row for row in catalog["departments"] if row["name"] == "Sanitation")
    suggestion_input = {"text": "Deep pothole on Market Road near a bus stop in Kothrud. A deep pothole in the broken road and loose asphalt", "category_id": category["id"],
                        "ward": "Kothrud", "latitude": 18.507, "longitude": 73.807}
    suggestion = client.post("/api/suggest", headers=citizen, json=suggestion_input).json()
    assert suggestion["category"] == "Potholes and roads"
    assert suggestion["department"] == "Road Maintenance"
    assert 0 < suggestion["confidence"] < 1
    assert suggestion["matches"]
    match = suggestion["matches"][0]
    assert "title" not in match and "description" not in match
    assert client.post(f"/api/complaints/{match['id']}/support", headers=citizen, json=suggestion_input).status_code == 200

    payload = {"title": "Deep pothole on Market Road", "description": "A pothole and broken road surface need asphalt repair.",
               "address": "Private residence Oak Example 123", "ward": "Lake Ward", "category_id": category["id"]}
    original = sample("pothole")
    invalid = post_form(client, "/api/complaints", citizen, payload, b"not an image")
    assert invalid.status_code == 422
    filed = post_form(client, "/api/complaints", citizen, payload, original)
    assert filed.status_code == 201, filed.text
    row = filed.json()
    assert row["reference"].startswith("CT-") and row["officer"] == "Rohan Desai"
    assert row["deadline"] - row["created_at"] == road_department["sla_hours"] * 3600
    detail = f"/api/complaints/{row['id']}"
    actions = detail + "/actions"
    demo = f"/api/demo/breach/{row['id']}"
    assert client.post(demo, headers=citizen).status_code == 403
    assert post_form(client, actions, road, {"action": "start"}).json()["state"] == "In Progress"
    assert post_form(client, actions, road, {"action": "transfer", "department_id": sanitation_department["id"]}).status_code == 422
    transfer = post_form(client, actions, road, {"action": "transfer", "department_id": sanitation_department["id"], "reason": "Inspect debris"})
    assert transfer.json()["deadline"] == row["deadline"]
    assert client.get(detail, headers=road).status_code == 404
    assert post_form(client, actions, sanitation, {"action": "transfer", "department_id": road_department["id"],
                                                    "reason": "Confirmed pavement defect"}).status_code == 200
    assert client.post(demo, headers=admin).json()["escalated"] == 1
    assert client.post(demo, headers=admin).json()["escalated"] == 0
    assert client.get(detail, headers=supervisor).json()["state"] == "Assigned"
    assert post_form(client, actions, road, {"action": "resolution", "work": "Repair", "reason": "Patched"}).status_code == 422
    proposal = {"action":"resolution","work":"Patch road","reason":"Patched"}
    for bad in (original, sample("pizza"), sample("selfie"),sample("room"),sample("laptop")):
        assert post_form(client,actions,road,proposal,bad).status_code==422
    assert not client.get(detail,headers=citizen).json()["resolutions"]
    assert post_form(client,actions,road,proposal,sample("road1")).status_code == 200
    photo = [item for item in client.get(detail, headers=citizen).json()["evidence"] if item["kind"] == "after"][0]
    assert photo["checks"]["decision"]=="ACCEPTED"
    assert not photo["checks"]["timestamp_available"]
    assert client.get(f"/api/evidence/{photo['id']}").status_code == 401
    assert client.get(f"/api/evidence/{photo['id']}", headers=citizen).headers["cache-control"] == "private, no-store"
    assert post_form(client, actions, road, {"action": "accept"}).status_code == 403
    assert post_form(client, actions, citizen, {"action": "reject"}).status_code == 422
    assert post_form(client, actions, citizen, {"action": "reject", "reason": "The pothole is still present."}).json()["state"] == "Disputed"
    assert client.get("/api/complaints?state=Disputed", headers=supervisor).json()["total"] >= 1
    assert post_form(client, actions, supervisor, {"action": "reopen", "reason": "Inspect the reported surface."}).json()["state"] == "Reopened"
    assert post_form(client, actions, road, {"action": "resolution", "work": "Repaired road surface", "reason": "Added new evidence"},
                     sample("road2")).status_code == 200
    assert post_form(client, actions, citizen, {"action": "accept"}).json()["state"] == "Citizen Verified"
    assert post_form(client, actions, citizen, {"action": "accept"}).status_code == 409
    complete = client.get(detail, headers=citizen).json()
    assert complete["original_deadline"] == row["deadline"]
    assert [attempt["decision"] for attempt in complete["resolutions"]] == ["reject", "accept"]
    events = [event["action"] for event in complete["timeline"]]
    assert events.count("transfer") == 2 and events.count("escalated") == 1 and events.count("accept") == 1
    assert complete["timeline"][-1]["actor_role"] == "citizen"
    public = client.get("/api/public")
    assert public.json()["verified"] == baseline["verified"] + 1
    assert "Private residence" not in public.text and "civictrace.test" not in public.text
    assert any("Recurring SLA breaches" in alert["title"] for alert in client.get("/api/dashboard", headers=supervisor).json()["alerts"])
    assert client.get("/api/notifications", headers=citizen).json()["unread"] > 0
    assert client.patch("/api/notifications", headers=citizen).status_code == 200
    assert client.get("/api/notifications", headers=citizen).json()["unread"] == 0

def test_supervisory_closure_is_separate(client, clean_case):
    citizen, officer, supervisor = [sign_in(client, role) for role in ("citizen", "officer", "supervisor")]
    row = post_form(client, "/api/complaints", citizen, {"title": "Broken road pavement", "description": "The broken road has a deep pothole.",
                    "address": "Fictional test avenue", "ward": "Private entry never published", "category_id": 1},sample("pothole")).json()
    actions = f"/api/complaints/{row['id']}/actions"
    assert post_form(client, actions, officer, {"action": "resolution", "reason": "Recorded", "work": "Work"},
                     sample("road1")).status_code == 200
    assert post_form(client, actions, supervisor, {"action": "close", "reason": "Too soon"}).status_code == 409
    assert post_form(client, actions, citizen, {"action": "reject", "reason": "Still damaged"}).status_code == 200
    prior = client.get("/api/public").json()
    assert post_form(client, actions, supervisor, {"action": "close", "reason": "Recorded a separate supervisory decision"}).json()["state"] == "Supervisor Closed"
    summary = client.get("/api/public")
    assert summary.json()["verified"] == prior["verified"]
    assert summary.json()["supervisor_closed"] == prior["supervisor_closed"] + 1
    assert "Private entry never published" not in summary.text

def test_frontend_assets_built_after_api_start(client, tmp_path, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "DIST", tmp_path)
    assert client.get("/assets/app.js").status_code == 404
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("export const app = 'CivicTrace';", encoding="utf-8")
    (tmp_path / "index.html").write_text("<main>CivicTrace</main>", encoding="utf-8")
    asset = client.get("/assets/app.js")
    assert asset.status_code == 200 and "export const app" in asset.text
    assert client.get("/transparency").text == "<main>CivicTrace</main>"
    assert client.get("/api/no-such-route").status_code == 404
