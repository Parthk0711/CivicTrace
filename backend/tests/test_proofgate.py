"""Local ProofGate acceptance tests. Real file provenance in samples/LICENSES.md."""
import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter
import pytest
from sqlalchemy import func,select

from app.db import Session
from app.models import Complaint,Audit,Evidence,OriginalPhoto,Resolution,Notification,Outbox
from app.relevance import evaluate,CATEGORIES
from test_workflow import sign_in,post_form,sample

DATA = dict(title="Broken asphalt",description="Deep pothole near Katraj bus stop causing traffic problems.",
            address="Bus stop",ward="Katraj",category_id=1)

@pytest.mark.parametrize("title,description,index,status",[
    ("Personal message","My friend is very handsome",0,"INVALID_COMPLAINT"),
    ("Wonderful food","I love pizza",1,"INVALID_COMPLAINT"),
    ("Testing 123","Testing testing 123",5,"INVALID_COMPLAINT"),
    ("Road damage","asdfghjkl qwertyuiop",0,"INVALID_COMPLAINT"),
    ("asdfghjkl","A large pothole in this road",0,"INVALID_COMPLAINT"),
    ("Road repair","Buy now limited offer for asphalt repair",0,"INVALID_COMPLAINT"),
    ("Good morning","Hello hello hello",7,"INVALID_COMPLAINT"),
    ("Road problem","Something is wrong",0,"DETAILS_NEEDED"),
    ("Not safe here","Asha is not safe around her neighbour",7,"SAFETY_REVIEW"),
    ("Harassment at bus stop","A man is harassing students near the bus stop",7,"VERIFIED"),
    ("Pothole in street","A deep pothole on the road near school",1,"CATEGORY_MISMATCH"),
    ("Pothole in street","Garbage is piling up on the pavement",0,"TEXT_CONFLICT"),
    ("Broken asphlt","Deep pothol near Katraj bus stop causing traffic problems.",0,"VERIFIED"),
    ("Garbage collection","Garbage has not been collected outside our society for the last four days.",1,"VERIFIED"),
    ("Streetlights out","Streetlights near the college entrance have stopped working, making the area unsafe at night.",3,"VERIFIED"),
    ("Leaking water pipeline","Water is leaking from a damaged pipeline near the main road.",2,"VERIFIED"),
    ("Drainage problem","Drainage water is overflowing onto the footpath.",4,"VERIFIED"),
    ("सड़क में गड्ढा","स्कूल के सामने सड़क पर गहरा गड्ढा है",0,"VERIFIED"),
    ("कचरा साचला","घरासमोर चार दिवसांपासून कचरा उचलला नाही",1,"VERIFIED"),
    ("Pani ka leakage","Gali ke paas pipe se pani bah raha hai",2,"VERIFIED"),
])
def test_text(title,description,index,status):
    assert evaluate(title,description,CATEGORIES[index])["status"]==status


def preview(client,who,blob,category=1,text="Deep pothole near school",case=None):
    form={"payload":json.dumps(dict(text=text,category_id=category))}
    if case: form["resolution_id"]=case
    return client.post("/api/validate-photo",headers={**who,"X-ProofGate":"2"},data=form,
                       files={"photo":("renamed-road.jpg",blob,"image/jpeg")})

def snapshot():
    with Session() as session:
        return [session.scalar(select(func.count()).select_from(m)) for m in (
            Complaint,Audit,Evidence,Resolution,Notification,Outbox)]

def blurred():
    out=BytesIO()
    with Image.open(BytesIO(sample("pothole"))) as img:
        img.filter(ImageFilter.GaussianBlur(9)).save(out,"JPEG")
    return out.getvalue()


def test_real_photos(client, clean_case,monkeypatch):
    citizen=sign_in(client,"citizen")
    assert client.post("/api/validate-complaint",json=DATA).status_code==401
    assert client.post("/api/validate-photo").status_code==401
    for name,category,text in [("pothole",1,"Deep pothole near school"),("garbage",2,"Garbage pile"),
           ("water",3,"Water pipe leak"),("bench",6,"Broken public bench"),("drain",5,"Blocked drain"),
           ("night",4,"Broken streetlight")]:
        response=preview(client,citizen,sample(name),category,text)
        assert response.json().get("status")=="ACCEPTED",(name,response.text)
    assert preview(client,citizen,sample("night2"),4,"Dark streetlight").json()["detail"]=="REJECTED_INVALID_FILE"
    for bad in ("selfie","pizza","dog","laptop","classroom","room"):
        assert preview(client,citizen,sample(bad)).status_code==422
    assert preview(client,citizen,sample("pizza"),3,"Broken water pipe").status_code==422
    assert preview(client,citizen,sample("garbage")).json()["detail"]=="REJECTED_CATEGORY_GARBAGE"
    for name in ("road1", "road2", "roadwork", "cracks"):
        result = preview(client, citizen, sample(name)).json()
        assert result["status"] == "REQUIRES_REVIEW"
        assert "DEFECT_UNCLEAR" in result["flags"]
    before=snapshot()
    for body,blob in [(DATA,None),(DATA,sample("pizza")),(dict(DATA,category_id=2),sample("pothole")),
                     (dict(DATA,title="Testing testing",validation="ACCEPTED"),sample("pothole")),
                     (dict(DATA,review_reason="Please let this through"),sample("pizza"))]:
        assert post_form(client,"/api/complaints",citizen,body,blob).status_code==422
    monkeypatch.setenv("PROOF_TIMEOUT_SECONDS","0.00001")
    assert post_form(client,"/api/complaints",citizen,DATA,sample("pothole")).status_code==503
    assert snapshot()==before


def test_edit_and_officer(client,clean_case):
    citizen,officer,supervisor=[sign_in(client,r) for r in ("citizen","officer","supervisor")]
    row=post_form(client,"/api/complaints",citizen,DATA,sample("pothole")).json()
    case=row["id"]
    path=f"/api/complaints/{case}"
    def details():return client.get(path,headers=citizen).json()
    original=details()
    with Session() as s:
        assert s.get(OriginalPhoto,original["evidence"][0]["id"]).source==sample("pothole")
    assert client.post(path+"/validate-existing",headers=citizen,json=DATA).json()["status"]=="ACCEPTED"
    assert client.post(path+"/validate-existing",headers=officer,json=DATA).status_code==403
    rev=original["timeline"][-1]["id"]
    def patch(body,photo=None):
        return client.patch(path,headers=citizen,data={"payload":json.dumps(dict(body,revision=rev))},
                            files={"photos":("edit.jpg",photo)} if photo else None)
    assert patch(DATA,sample("pizza")).status_code==422
    assert patch(dict(DATA,category_id=2,title="Garbage on the street",description="Garbage pile left near school")).status_code==422
    assert details()["timeline"]==original["timeline"]
    assert patch(dict(DATA,title="Deep pothole on school road")).status_code==200
    assert patch(DATA).status_code==409
    rev=details()["timeline"][-1]["id"]
    assert patch(dict(DATA,title="Damaged asphalt road",description="Broken road with cracks outside the school"),sample("cracks")).status_code==200
    assert len(details()["evidence"])==2 and details()["deadline"]==original["deadline"]
    assert preview(client,citizen,sample("road1"),case=case).status_code==403
    action={"action":"resolution","reason":"Inspection complete","work":"Fixed asphalt","request_review":True}
    for bad in [sample("pothole"),sample("cracks"),sample("selfie"),sample("pizza"),blurred(),b"junk"]:
        assert post_form(client,path+"/actions",officer,action,bad).status_code==422
    assert not details()["resolutions"]
    assert preview(client,officer,sample("road1"),case=case).status_code==200
    assert preview(client,officer,sample("roadwork"),case=case).json()["status"]=="REQUIRES_REVIEW"
    assert post_form(client,path+"/actions",citizen,{"action":"withdraw","reason":"No longer needed"}).json()["state"]=="Withdrawn"
    assert len(details()["evidence"])==2


def test_review_before_assignment(client,clean_case):
    citizen,supervisor=[sign_in(client,r) for r in ("citizen","supervisor")]
    body=dict(DATA,review_reason="Unsafe to enter fast moving traffic.")
    before=snapshot()
    res=post_form(client,"/api/complaints",citizen,body)
    assert res.status_code==202 and res.json()=={"review":True}
    assert snapshot()[:4]==before[:4] and snapshot()[-1]==before[-1]
    assert client.get("/api/proof-reviews",headers=citizen).status_code==403
    queue=client.get("/api/proof-reviews",headers=supervisor).json()
    route="/api/proof-reviews/"+str(queue[-1]["id"])
    decision={"approve":True,"note":"Safe alternative confirmed"}
    assert client.post(route,headers=citizen,json=decision).status_code==403
    assert client.post(route,headers=supervisor,json=decision).status_code==200
    assert client.post(route,headers=supervisor,json=decision).status_code==409
    assert snapshot()[0]==before[0]+1


def test_resolution_review(client,clean_case):
    citizen,officer,supervisor=[sign_in(client,r) for r in ("citizen","officer","supervisor")]
    row=post_form(client,"/api/complaints",citizen,DATA,sample("pothole")).json()
    path=f"/api/complaints/{row['id']}/actions"
    proposal={"action":"resolution","reason":"Patched surface","work":"Fixed road"}
    photo=sample("cracks")
    assert post_form(client,path,officer,proposal,photo).status_code==422
    result=post_form(client,path,officer,dict(proposal,request_review=True),photo)
    assert result.json()["state"]=="Resolution review"
    assert post_form(client,path,citizen,{"action":"accept"}).status_code==409
    with Session() as s:
        attempt = s.scalar(select(Resolution).where(Resolution.complaint_id == row["id"]))
        attempt.submitted_at -= 30 * 86400
        s.commit()
    assert post_form(client,path,supervisor,{"action":"approve_resolution","reason":"Review performed on site"}).json()["state"]=="Awaiting Citizen Verification"
    assert post_form(client,path,supervisor,{"action":"close","reason":"Premature closure"}).status_code==409
    assert post_form(client,path,citizen,{"action":"reject","reason":"Still broken"}).json()["state"]=="Disputed"
    assert post_form(client,path,supervisor,{"action":"reopen","reason":"Please repair"}).status_code==200
    assert post_form(client,path,officer,proposal,photo).status_code==422


def test_cavity_photos_and_unavailable_model(client, clean_case, monkeypatch):
    from app import vision
    citizen = sign_in(client, "citizen")
    for scene in ("pothole", "asphalt-hole"):
        assert preview(client, citizen, sample(scene)).json()["status"] == "ACCEPTED"

    def unavailable():
        raise RuntimeError("image model unavailable")

    monkeypatch.setattr(vision, "encoder", unavailable)
    response = preview(client, citizen, sample("pothole"))
    assert response.status_code == 503
    assert response.json()["detail"] == "VALIDATION_UNAVAILABLE"
