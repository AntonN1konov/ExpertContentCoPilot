from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models import MaterialType


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginBody(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordBody(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    reset_token: str | None = None


class ResetPasswordBody(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class ReleaseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)


class ReleaseUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=500)


class ReleaseOut(BaseModel):
    id: str
    title: str
    owner_id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MaterialCreateLink(BaseModel):
    type: MaterialType = MaterialType.LINK
    link_url: str = Field(min_length=1, max_length=2048)


class MaterialCreateNote(BaseModel):
    type: MaterialType = MaterialType.NOTE
    note_text: str = Field(min_length=1)


class MaterialOut(BaseModel):
    id: str
    release_id: str
    type: str
    link_url: str | None
    note_text: str | None
    file_original_name: str | None
    download_url: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AIChatBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=32000)
    include_materials: bool = False


class AIChatResponse(BaseModel):
    response: str
    request_id: str


class AIRequestLogOut(BaseModel):
    id: str
    prompt: str
    response: str
    model_name: str | None
    materials_context_included: bool
    created_at: datetime

    model_config = {"from_attributes": True}
