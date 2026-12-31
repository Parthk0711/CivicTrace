"""Server-authoritative intake and citizen edits. Reviews are separate from complaints."""
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from .auth import current_user, limited, require
from .db import SQLITE, database
from .ml import predict
from .models import Audit, Category, Evidence, Notification, OriginalPhoto, ProofReview, User, now
from .relevance import evaluate
from .schemas import Submission, Verification
from .vision import reject, screen, stored
from .workflow import ACTIVE, audit, evidence, lookup, notify, staff, submit

router = APIRouter(prefix="/api")
SOFT = ("SAFETY_REVIEW","REVIEW_TEXT")


@router.post("/validate-complaint")
def validate(data: Verification, request: Request, session=Depends(database), user=Depends(current_user)):
    require(user,"citizen")
    limited(session,request,f"text-{user.id}",180,900)
    category = session.get(Category,data.category_id) if data.category_id else None
    return evaluate(data.title,data.description,category.name if category else "")


def photo_source(session, row):
    original = session.get(OriginalPhoto,row.id)
    return original.source if original else stored(row)


def check_existing(session,user,row,category,text):
    ids = row.prediction.get("current_photos")
    base = select(Evidence).where(Evidence.complaint_id==row.id,Evidence.kind=="before")
    retained = list(session.scalars(base.where(Evidence.id.in_(ids)) if ids is not None else base.order_by(Evidence.id).limit(4)))
    flags=[]
    for record in retained:
        upload = UploadFile(file=io.BytesIO(photo_source(session,record)))
        prior = screen(session,user,category.name,text,[upload],retained_id=record.id,review=True)
        flags.extend(prior[0][5]["flags"])
    return retained, flags


@router.post("/complaints/{complaint_id}/validate-existing")
def validate_existing(complaint_id:int, data:Verification, request:Request,
                      session=Depends(database),user=Depends(current_user)):
    require(user,"citizen")
    limited(session,request,f"photo-{user.id}",100,900)
    existing=lookup(session,user,complaint_id)
    category=session.get(Category,data.category_id) if data.category_id else None
    if not category or existing.state not in ACTIVE:
        reject("EDIT_LOCKED")
    photos, flags=check_existing(session,user,existing,category,data.title+" "+data.description)
    if not photos:
        reject("PHOTO_REQUIRED")
    return {"status":"REQUIRES_REVIEW" if flags else "ACCEPTED","flags":flags}


def intake(session,user,data,photos,edit_id=None,supervisor=None,note=""):
    category = session.get(Category,data.category_id)
    if not category:
        reject("Choose a valid category.")
    verdict = evaluate(data.title,data.description,category.name)
    reason = data.review_reason.strip()
    flags = []
    if verdict["status"] != "VERIFIED":
        if verdict["status"] not in SOFT:
            reject(verdict["status"])
        flags.append(verdict["status"])
    existing = None
    if edit_id:
        existing = lookup(session,user,edit_id,lock=True)
        if existing.state not in ACTIVE:
            raise HTTPException(409,"EDIT_LOCKED")
        last = session.scalar(select(Audit.id).where(Audit.complaint_id==edit_id,Audit.action!="note").order_by(Audit.id.desc()))
        if last!=data.revision:
            raise HTTPException(409,"STALE_EDIT")
    text = data.title+" "+data.description
    retained = []
    if existing and not photos:
        retained, prior_flags = check_existing(session,user,existing,category,text)
        flags.extend(prior_flags)
    if not photos and not retained and verdict["required"]:
        flags.append("PHOTO_REQUIRED")
    prepared = screen(session,user,category.name,text,photos,review=True,persist=True)
    for item in prepared:
        flags.extend(item[5]["flags"])
    if flags and len(reason)<12:
        reject("PHOTO_REQUIRED" if "PHOTO_REQUIRED" in flags else "REQUIRES_REVIEW")
    payload = data.model_dump(exclude={"turnstile_token"})
    if (flags or reason) and not supervisor:
        if len(reason)<12:
            reject("REVIEW_REASON")
        if len(photos)>1:
            reject("REVIEW_ONE")
        record = ProofReview(citizen_id=user.id,edit_id=edit_id,payload=payload,flags=flags,
                             source=prepared[0][6] if prepared else None,preview=prepared[0][0] if prepared else None)
        session.add(record)
        session.flush()
        for uid in session.scalars(select(User.id).where(User.role=="supervisor")):
            session.add(Notification(user_id=uid,event_key=f"intake-{record.id}",message="ProofGate · New manual review request",category="alerts",tone="attention"))
        return None
    fields = data.model_dump(exclude={"turnstile_token","review_reason","revision"})
    prediction = predict(text)
    if existing:
        row = existing
        previous = {key:getattr(row,key) for key in fields}
        if row.category_id != category.id:
            row.department_id = category.department_id
            row.officer_id = staff(session,category.department_id)
        for key,value in fields.items():
            setattr(row,key,value)
        event = audit(session,row,"edit",user,details={"previous_fields":previous,"previous_prediction":row.prediction})
        notify(session,row,event)
    else:
        row = submit(session,user,fields,prediction)
    evidence_rows = evidence(session,row,photos,"before",prepared=prepared) or retained
    row.prediction = {**prediction,"current_photos":[item.id for item in evidence_rows],
                      "checked_at":now(),"reviewed":bool(supervisor)}
    if supervisor:
        audit(session,row,"intake_approved",supervisor,note,details={"flags":flags})
    return row


@router.patch("/complaints/{complaint_id}")
def edit(complaint_id:int, request:Request,payload:str=Form(...), photos:list[UploadFile]=File(default=[]),
         session=Depends(database),user=Depends(current_user)):
    require(user,"citizen")
    limited(session,request,f"edit-{user.id}",20,3600)
    data=Submission.model_validate_json(payload)
    row=intake(session,user,data,photos,complaint_id)
    session.commit()
    return {"id":row.id} if row else JSONResponse({"review":True},status_code=202)


@router.get("/proof-reviews")
def pending(session=Depends(database),user=Depends(current_user)):
    require(user,"supervisor")
    items=session.execute(select(ProofReview, ProofReview.preview.is_not(None)).where(ProofReview.decision.is_(None)).order_by(ProofReview.id).limit(30))
    return [{"id":item.id,"edit_id":item.edit_id,"payload":item.payload,"flags":item.flags,
             "photo":has_preview,"category":session.get(Category,item.payload["category_id"]).name} for item,has_preview in items]


@router.get("/proof-reviews/{review_id}/photo")
def preview(review_id:int,session=Depends(database),user=Depends(current_user)):
    require(user,"supervisor")
    item=session.get(ProofReview,review_id)
    if not item or item.decision or not item.preview:
        raise HTTPException(404,"No photo")
    return Response(item.preview,media_type="image/jpeg",headers={"Cache-Control":"private, no-store"})


class Decision(BaseModel):
    approve: bool
    note: str=Field(min_length=4,max_length=500)


@router.post("/proof-reviews/{review_id}")
def decide(review_id:int,data:Decision,request:Request,session=Depends(database),user=Depends(current_user)):
    require(user,"supervisor")
    limited(session,request,f"decide-{user.id}",80,900)
    if SQLITE:
        session.execute(update(ProofReview).where(ProofReview.id==review_id).values(id=ProofReview.id))
    item=session.scalar(select(ProofReview).where(ProofReview.id==review_id).with_for_update())
    if not item or item.decision or len(data.note.strip())<4:
        raise HTTPException(409,"Review unavailable or missing reason.")
    owner=session.get(User,item.citizen_id)
    row=None
    if data.approve:
        require(owner,"citizen")
        photos=[UploadFile(file=io.BytesIO(item.source))] if item.source else []
        row=intake(session,owner,Submission(**item.payload),photos,item.edit_id,user,data.note)
        if photos:
            uploaded=session.scalar(select(Evidence).where(Evidence.complaint_id==row.id).order_by(Evidence.id.desc()))
            uploaded.uploaded_at=item.created_at
    item.source=item.preview=None
    item.decision="approved" if row else "declined"
    item.decided_by,item.decided_at,item.note=user.id,now(),data.note
    session.add(Notification(user_id=owner.id,complaint_id=row.id if row else item.edit_id,
                event_key=f"review-{item.id}",message=f"ProofGate · {item.decision} · {item.note}"[:300]))
    item.payload={}
    session.commit()
    return {"status":item.decision}
