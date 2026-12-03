"""Request and response models: the JSON contract the React app is typed against."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Status = Literal["open", "pending", "resolved", "closed"]
Priority = Literal["low", "normal", "high", "urgent"]
View = Literal["all", "mine", "unassigned", "urgent"]
Sort = Literal["newest", "oldest", "priority"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")
SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"


def check_subject(value: str) -> str:
    value = value.strip()
    if not 3 <= len(value) <= 120:
        raise ValueError(SUBJECT_ERROR)
    return value


def check_email(value: str) -> str:
    value = value.strip()
    if not EMAIL_RE.match(value):
        raise ValueError(EMAIL_ERROR)
    return value


class User(BaseModel):
    id: int
    username: str
    display_name: str
    role: Literal["admin", "agent"]


class Customer(BaseModel):
    id: int
    name: str
    email: str
    company: str


class Meta(BaseModel):
    users: list[User]
    customers: list[Customer]


class LoginIn(BaseModel):
    username: str
    password: str


class TicketRow(BaseModel):
    id: int
    subject: str
    status: Status
    priority: Priority
    customer_id: int
    customer_name: str
    assignee_id: int | None
    assignee_name: str | None
    created_at: str
    updated_at: str


class TicketPage(BaseModel):
    total: int
    items: list[TicketRow]


class Facets(BaseModel):
    status: dict[str, int]


class ViewCounts(BaseModel):
    all: int
    mine: int
    unassigned: int
    urgent: int


class Attachment(BaseModel):
    id: int
    filename: str
    content_type: str
    size: int
    uploaded_at: str


class TimelineItem(BaseModel):
    kind: Literal["description", "comment", "event"]
    id: str
    at: str
    author: str
    author_role: Literal["customer", "user"]
    body: str | None = None
    field: str | None = None
    old_value: str | None = None
    new_value: str | None = None


class TicketDetail(TicketRow):
    description: str
    contact_email: str
    customer_email: str
    customer_company: str
    attachments: list[Attachment]
    timeline: list[TimelineItem]


class TicketPatch(BaseModel):
    """Only the fields present in the body are changed; `"assignee_id": null` unassigns."""

    subject: str | None = None
    status: Status | None = None
    priority: Priority | None = None
    assignee_id: int | None = None
    contact_email: str | None = None

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return None if v is None else check_subject(v)

    @field_validator("contact_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return None if v is None else check_email(v)


class BulkStatusIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=10_000)
    status: Status


class BulkStatusOut(BaseModel):
    updated: int


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Reply cannot be empty")
        return v.strip()


class Deleted(BaseModel):
    undo_token: str


class Created(BaseModel):
    id: int


class BoardColumn(BaseModel):
    status: Status
    total: int
    tickets: list[TicketRow]


class Board(BaseModel):
    columns: list[BoardColumn]


class Tile(BaseModel):
    value: int
    trend: float | None = None


class DayCount(BaseModel):
    date: str
    count: int


class TopCustomer(BaseModel):
    id: int
    name: str
    company: str
    count: int


class Dashboard(BaseModel):
    open_tickets: Tile
    urgent_open: Tile
    created_today: Tile
    resolved_week: Tile
    by_status: dict[str, int]
    per_day: list[DayCount]
    top_customers: list[TopCustomer]
