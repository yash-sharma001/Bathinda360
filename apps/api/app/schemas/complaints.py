import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM, CodeRef, UserRef, WardRef


class ComplaintCreate(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    category_id: uuid.UUID | None = None
    ward_id: uuid.UUID | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    address_text: str | None = Field(None, max_length=255)
    landmark: str | None = Field(None, max_length=255)


class SuggestIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field("", max_length=4000)
    latitude: float | None = None
    longitude: float | None = None


class TriageIn(BaseModel):
    category_id: uuid.UUID
    priority: str = Field(pattern=r"^(LOW|MEDIUM|HIGH|CRITICAL)$")
    department_id: uuid.UUID | None = None
    note: str | None = Field(None, max_length=1000)


class AssignIn(BaseModel):
    assignee_id: uuid.UUID
    note: str | None = Field(None, max_length=1000)
    due_at: datetime | None = None


class NoteIn(BaseModel):
    note: str | None = Field(None, max_length=2000)


class RequiredNoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=2000)


class ReviewIn(BaseModel):
    approve: bool
    note: str | None = Field(None, max_length=2000)


class RejectIn(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class DuplicateIn(BaseModel):
    original_id: uuid.UUID


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    satisfied: bool
    comment: str | None = Field(None, max_length=1000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    internal: bool = True


class CategoryOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    name_pa: str | None
    name_hi: str | None
    default_priority: str
    sla_hours: int
    authority: str
    department: CodeRef | None
    is_demo: bool


class CitizenContact(BaseModel):
    full_name: str
    phone: str | None
    email: str | None


class ComplaintListItem(ORM):
    id: uuid.UUID
    reference_no: str
    title: str
    status: str
    priority: str
    authority: str
    category: CodeRef | None
    department: CodeRef | None
    ward: WardRef | None
    current_assignee: UserRef | None
    latitude: float | None
    longitude: float | None
    sla_due_at: datetime | None
    start_due_at: datetime | None = None
    confirm_requested_at: datetime | None = None
    is_overdue: bool
    escalation_level: int
    triaged: bool
    ai_category_code: str | None
    created_at: datetime
    updated_at: datetime
    is_demo: bool
    address_text: str | None = None
    landmark: str | None = None
    citizen_name: str | None = None


class HistoryOut(ORM):
    id: uuid.UUID
    from_status: str | None
    to_status: str
    note: str | None
    is_public: bool
    created_at: datetime
    changed_by: UserRef | None


class AttachmentOut(ORM):
    id: uuid.UUID
    kind: str
    file_name: str
    mime_type: str
    size_bytes: int
    created_at: datetime
    ai_analysis: dict | None
    url: str


class CommentOut(ORM):
    id: uuid.UUID
    body: str
    is_internal: bool
    created_at: datetime
    author: UserRef


class AssignmentOut(ORM):
    id: uuid.UUID
    assignee: UserRef
    assigned_by: UserRef | None
    method: str
    reason: str | None
    note: str | None
    due_at: datetime | None
    is_active: bool
    created_at: datetime
    ended_at: datetime | None


class FeedbackOut(ORM):
    rating: int
    satisfied: bool
    comment: str | None
    created_at: datetime


class ComplaintDetail(ComplaintListItem):
    description: str
    address_text: str | None
    landmark: str | None
    source: str
    external_ref: str | None
    ai_suggestion: dict | None
    ai_reviewed_at: datetime | None
    triaged_at: datetime | None
    first_response_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    duplicate_of_id: uuid.UUID | None
    citizen: CitizenContact | None
    history: list[HistoryOut]
    attachments: list[AttachmentOut]
    comments: list[CommentOut]
    assignments: list[AssignmentOut]
    feedback: FeedbackOut | None
    allowed_actions: list[str]
    workflow: dict


class ConfirmIn(BaseModel):
    done: bool
    note: str | None = Field(None, max_length=1000)
    rating: int | None = Field(None, ge=1, le=5)
