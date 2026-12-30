from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .auth import require
from .models import Feedback, now
from .workflow import audit, notify, latest_resolution, lookup, serialize

TAGS = ("Quick response", "Helpful officer", "Good quality work", "Clearly communicated updates",
        "Delayed response", "Poor communication", "Incomplete work", "Needs improvement")
Score = Annotated[int, Field(strict=True, ge=1, le=5)]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: Score
    dimensions: dict[Literal["quality", "timeliness", "communication", "experience"], Score] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list, max_length=8)
    comment: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_tags(self):
        if len(set(self.tags)) != len(self.tags) or set(self.tags).difference(TAGS):
            raise ValueError("Invalid tags")
        return self


def own_review(session, complaint_id):
    return session.scalar(select(Feedback).where(Feedback.complaint_id == complaint_id))


def save_review(session, user, complaint_id, data, edit):
    require(user, "citizen")
    row = lookup(session, user, complaint_id, lock=True)
    attempt = latest_resolution(session, row)
    if row.state != "Citizen Verified" or not attempt or attempt.decision != "accept":
        raise HTTPException(409, "REVIEW_INELIGIBLE")
    item = own_review(session, row.id)
    if bool(item) != edit:
        raise HTTPException(409, "REVIEW_CONFLICT")
    if not item:
        item = Feedback(complaint_id=row.id, citizen_id=user.id, department_id=row.department_id,
                        resolution_id=attempt.id)
        session.add(item)
    elif item.citizen_id != user.id:
        raise HTTPException(403, "REVIEW_INELIGIBLE")
    previous = item.rating
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    item.updated_at = now()
    session.flush()
    # Audit actor, time and rating changes without copying private text into shared history.
    event = audit(session, row, "feedback_edited" if edit else "feedback_submitted", user,
          details={"feedback_id": item.id, "previous_rating": previous, "rating": item.rating})
    notify(session, row, event, roles=("supervisor",) if item.rating <= 2 else ())
    session.commit()
    return serialize(item)


def satisfaction(session, rows, departments, minimum=1):
    eligible = [r.id for r in rows if r.state == "Citizen Verified"]
    items = session.execute(select(Feedback.rating, Feedback.department_id, Feedback.tags,
                                   Feedback.created_at).where(Feedback.complaint_id.in_(eligible))).all()
    if len(items) < minimum:
        return None
    def breakdown(group):
        n = len(group)
        return {"count": n, "average": round(sum(x.rating for x in group) / n, 2),
                "satisfied": sum(x.rating >= 4 for x in group) / n}
    units, months, themes = defaultdict(list), defaultdict(list), Counter()
    for item in items:
        units[departments[item.department_id]].append(item)
        months[datetime.fromtimestamp(item.created_at, timezone.utc).strftime("%Y-%m")].append(item)
        themes.update(item.tags)
    def series(values):
        return [{"name": name, **breakdown(group)} for name, group in sorted(values.items()) if len(group) >= minimum]
    return {**breakdown(items), "eligible": len(eligible), "response": len(items) / len(eligible),
            "distribution": [sum(x.rating == value for x in items) for value in range(1, 6)],
            "departments": series(units), "months": series(months),
            "themes": [{"name": name, "count": n} for name, n in themes.most_common() if n >= minimum]}
