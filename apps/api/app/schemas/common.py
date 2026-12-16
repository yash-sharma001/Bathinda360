import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class PageParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Ref(ORM):
    id: uuid.UUID
    name: str


class CodeRef(ORM):
    id: uuid.UUID
    code: str
    name: str


class WardRef(ORM):
    id: uuid.UUID
    number: int
    name: str
    is_demo: bool


class UserRef(ORM):
    id: uuid.UUID
    full_name: str
    designation: str | None = None


class DataProvenance(BaseModel):
    """Attached to every analytics payload so leaders can see period, freshness and demo status."""

    period_start: datetime | None
    period_end: datetime | None
    generated_at: datetime
    latest_record_at: datetime | None
    includes_demo_data: bool
    source: str = "Bathinda 360 database"
    notes: list[str] = []


class Message(BaseModel):
    message: str
