from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

class MessageResponse(BaseModel):
    message: str

class UserRegisterInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    first_name: str
    last_name: str | None = None


class UserLoginInput(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordInput(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)


class ResetPasswordInput(BaseModel):
    email: EmailStr
    code: str = Field(min_length=1, max_length=32)
    new_password: str = Field(min_length=8)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["viewer", "analyst", "curator", "admin"]
