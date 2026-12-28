from uuid import UUID

from pydantic import BaseModel


class ErrorBody(BaseModel):
    detail: str


class MessageBody(BaseModel):
    msg: str


class StatusBody(BaseModel):
    status: str


class UserBody(BaseModel):
    id: UUID


class AuthStateBody(BaseModel):
    authenticated: bool
    has_token: bool
