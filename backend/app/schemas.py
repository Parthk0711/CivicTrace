from typing import Literal

from pydantic import BaseModel, Field, model_validator

class Location(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    ward: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both map coordinates.")
        return self

class Suggestion(Location):
    text: str = Field(min_length=3, max_length=5200)
    category_id: int | None = Field(default=None, gt=0)

class Verification(BaseModel):
    title: str = Field(max_length=160)
    description: str = Field(max_length=5000)
    category_id: int | None = Field(default=None, gt=0)


class Submission(Location):
    review_reason: str = Field(default="", max_length=500)
    revision: int | None = None
    turnstile_token: str = ""
    title: str = Field(min_length=4, max_length=160)
    description: str = Field(min_length=10, max_length=5000)
    address: str = Field(min_length=3, max_length=300)
    ward: str = Field(min_length=2, max_length=100)
    category_id: int = Field(gt=0)
    priority: Literal["Routine", "Urgent"] = "Routine"

    @model_validator(mode="after")
    def normalize(self):
        for field, minimum in (("title", 4), ("description", 10), ("address", 3), ("ward", 2)):
            value = getattr(self, field).strip()
            if len(value) < minimum:
                raise ValueError(f"Enter a valid {field}.")
            setattr(self, field, value)
        return self

class Action(BaseModel):
    request_review: bool = False
    action: Literal["withdraw", "approve_resolution", "start", "progress", "note", "clarification", "transfer", "resolution", "recategorize",
                    "accept", "reject", "supplement", "reopen", "close", "reassign", "deadline"]
    reason: str = Field(default="", max_length=3000)
    work: str = Field(default="", max_length=200)
    department_id: int | None = Field(default=None, gt=0)
    category_id: int | None = Field(default=None, gt=0)
    officer_id: int | None = Field(default=None, gt=0)
    deadline: int | None = None

class DepartmentInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    sla_hours: int = Field(ge=1, le=8760)
    verification_hours: int = Field(default=72, ge=24, le=8760)
    escalation_role: Literal["supervisor", "admin"] = "supervisor"

class CategoryInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    department_id: int = Field(gt=0)

class RoleInput(BaseModel):
    role: Literal["citizen", "officer", "supervisor", "admin"]
    department_id: int | None = Field(default=None, gt=0)
