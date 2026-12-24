"""The web app's side of connecting apps such as Claude: the question whether an app may connect,
and the list of connected ones. `oauth` does the rest."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AnyUrl, BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from cepi_api import oauth
from cepi_api.auth import CurrentUser
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import AppConnection, OAuthClient

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class AskingApp(BaseModel):
    """An app that wants to connect."""

    name: str = Field(
        description="What the app calls itself; any program can use any name. "
        "Empty when it said none."
    )
    return_host: str = Field(description="Where the person is sent back to.")
    on_this_computer: bool


class Answer(BaseModel):
    request: str = Field(description="The signed request, as in the page's address.")
    allow: bool


class SendBack(BaseModel):
    url: str = Field(description="Where the browser goes next: back to the app, with the answer.")


def _read_request(db: Session, signed: str, settings: Settings) -> oauth.ConnectRequest:
    request = oauth.read_request(signed, settings)
    if request is None or db.get(OAuthClient, request.client_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such request, or it is too old")
    return request


@router.get("/connect")
def get_asking_app(
    request: Annotated[str, Query()], _user: CurrentUser, db: DbSession, settings: AppSettings
) -> AskingApp:
    asked = _read_request(db, request, settings)
    address = AnyUrl(asked.redirect_uri)
    return AskingApp(
        name=db.get_one(OAuthClient, asked.client_id).name,
        return_host=address.host or "",
        on_this_computer=oauth.is_local(address),
    )


@router.post("/connect")
def answer_app(answer: Answer, user: CurrentUser, db: DbSession, settings: AppSettings) -> SendBack:
    asked = _read_request(db, answer.request, settings)
    return SendBack(url=oauth.allow(db, user.id, asked) if answer.allow else oauth.refuse(asked))


class ConnectedApp(BaseModel):
    id: uuid.UUID
    name: str
    connected_at: datetime
    last_used_at: datetime


class ConnectedApps(BaseModel):
    mcp_url: str = Field(description="The address to give to Claude.")
    apps: list[ConnectedApp]


@router.get("/connected-apps")
def list_connected_apps(user: CurrentUser, db: DbSession, settings: AppSettings) -> ConnectedApps:
    rows = db.execute(
        select(
            AppConnection.id,
            OAuthClient.name,
            AppConnection.created_at.label("connected_at"),
            AppConnection.last_used_at,
        )
        .join(OAuthClient, OAuthClient.id == AppConnection.client_id)
        .where(AppConnection.user_id == user.id, oauth.is_connected())
        .order_by(AppConnection.created_at.desc())
    )
    return ConnectedApps(
        mcp_url=oauth.mcp_url(settings),
        apps=[ConnectedApp.model_validate(row, from_attributes=True) for row in rows],
    )


@router.delete("/connected-apps/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_app(connection_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Ends the app's access at once. Fine when it is already gone."""
    db.execute(
        delete(AppConnection).where(
            AppConnection.id == connection_id, AppConnection.user_id == user.id
        )
    )
    db.commit()
