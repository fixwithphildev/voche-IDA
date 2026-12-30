"""
Chats and messages (milestone 2.3, step 5b). A message is a text, files or both, and is never edited.
"""
from datetime import datetime
from typing import Annotated, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from app.schemas.connections import Person
from app.schemas.request import RequestStatus

MAX_MESSAGE = 4000
MAX_GROUP = 50


class ChatRequest(BaseModel):
    """The Request a chat is about."""
    id: UUID
    title: str
    status: RequestStatus


class ChatCommunity(BaseModel):
    """The community, committee, joint space or working group a chat belongs to."""
    slug: str
    name: str
    is_group: bool = False  # a working group


class ChatMember(BaseModel):
    person: Person
    role: Literal["owner", "member"]
    joined_at: datetime


class MessageFile(BaseModel):
    id: UUID
    file_name: str
    content_type: str
    file_size: int


class LastMessage(BaseModel):
    body: Optional[str] = None      # empty when it was deleted, or only has files
    file_count: int = 0
    is_deleted: bool
    is_mine: bool
    created_at: datetime


class ChatOut(BaseModel):
    id: UUID
    # group_chat: of a Request. member_group: a member started it. community_chat: of a community or a working group
    channel_type: Literal["direct", "group_chat", "community_chat", "member_group"]
    title: Optional[str] = None     # group chats; a direct chat is named after the other person
    request: Optional[ChatRequest] = None
    community: Optional[ChatCommunity] = None
    can_moderate: bool = False      # delete what others wrote: only in the chat of a community
    members: List[ChatMember]       # empty for the chat of a community: its page has them, unless it keeps them to itself
    member_count: int
    my_role: Literal["owner", "member"]
    is_quiet: bool = False          # I turned its notifications off
    unread: int
    last_message: Optional[LastMessage] = None
    created_at: datetime
    last_message_at: Optional[datetime] = None
    # On a single chat: whether I can write in it now, and why not
    can_send: Optional[bool] = None
    send_refusal: Optional[str] = None


class MessageOut(BaseModel):
    id: UUID
    channel_id: UUID
    sender: Optional[Person] = None
    body: Optional[str] = None      # empty when it was deleted, or only has files
    files: List[MessageFile] = []
    file_count: int = 0             # more than there are in files: the others are gone, with the account of the sender
    is_deleted: bool
    is_mine: bool
    created_at: datetime


class MessagePage(BaseModel):
    """Messages oldest first. has_more: there are older ones (ask again with before=<first id>)."""
    data: List[MessageOut]
    has_more: bool


class Unread(BaseModel):
    """Without the chats I made quiet."""
    unread: int     # messages I haven't read
    chats: int      # chats with something unread


def _clean(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError("Write something first")
    return value


class MessageIn(BaseModel):
    body: str = Field(..., max_length=MAX_MESSAGE)

    @field_validator("body")
    @classmethod
    def not_empty(cls, value: str) -> str:
        return _clean(value)


class DirectChatIn(BaseModel):
    user_id: UUID
    request_id: Optional[UUID] = None   # a chat about this Request: one of you posted it, the other answered


class GroupChatIn(BaseModel):
    """With a Request: its author and people who answered it. Without: me and some of my connections."""
    request_id: Optional[UUID] = None
    title: Optional[str] = Field(None, max_length=150)  # empty: the title of the Request
    member_ids: List[UUID] = Field(..., min_length=1, max_length=MAX_GROUP - 1)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None

    @model_validator(mode="after")
    def has_a_name(self):
        if not self.request_id and not self.title:
            raise ValueError("Give the chat a name")
        return self


class ChatName(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class QuietIn(BaseModel):
    quiet: bool


class MembersIn(BaseModel):
    user_ids: List[UUID] = Field(..., min_length=1, max_length=MAX_GROUP - 1)
