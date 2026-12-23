from pydantic import BaseModel, Field, ConfigDict
from typing import Optional

class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=5, max_length=32)
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    phone: str
    password: str

class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=80)
    bio: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=13, le=120)
    social_links: Optional[dict[str, str]] = None

class CircleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None

class CircleMemberAdd(BaseModel):
    user_id: int

class MessageCreate(BaseModel):
    recipient_id: Optional[int] = None
    circle_id: Optional[int] = None
    body: Optional[str] = None
    message_type: str = "text"
    media_key: Optional[str] = None
    media_name: Optional[str] = None
    media_mime: Optional[str] = None
    reply_to_id: Optional[int] = None

class EditMessage(BaseModel):
    body: str = Field(min_length=1)

class ReactionIn(BaseModel):
    emoji: str = Field(min_length=1, max_length=32)

class ReportIn(BaseModel):
    reported_user_id: int
    reason: str = Field(min_length=3, max_length=2000)
