"""What every endpoint shares: the database, who is asking, the model, and the work that goes on
in the background. There is one `Server` for each app, and they share what there is one of: the
model, the log and the keys."""

from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from typing import Annotated, cast
from uuid import UUID

import psycopg
from fastapi import Depends, Request, Response
from starlette.exceptions import HTTPException

from redoubt.api.background import Background, Looked, OneFile, OneModel
from redoubt.api.guard import COOKIE, read_cookies
from redoubt.api.log import ServerLog
from redoubt.api.services import Services
from redoubt.api.session import LIFETIME, Session, read_session
from redoubt.approvals import Connection
from redoubt.ask import Caller, OnPurpose, ask_purpose, identify
from redoubt.chats import Talk
from redoubt.db.bootstrap import APP_ROLE
from redoubt.members import Member, list_members
from redoubt.providers.base import NOT_DOWNLOADED, ModelProvider, Unreachable
from redoubt.providers.one_thread import Models
from redoubt.sessions import SessionError
from redoubt.signing import derive_key

APP = "redoubt.app"  # in a request's scope: the app that its address names


class NoDatabase(Exception):
    """Internal: a request could not connect to the database, so it did nothing."""


class Server:
    def __init__(self, services: Services, first: "Server | None" = None) -> None:
        """`first`: the server of the first app, for each one after it."""
        self.beside: Sequence[Services] = (services,)  # every app here, this one too
        models = services.local if isinstance(services.local, Models) else None
        if models is not None:
            services = replace(
                services,
                no_model=models.missing,
                model_loaded=models.loaded,
                model_about=models.about,
                model_fix=models.fix,
            )
        self.services = services
        self.surface = services.surface
        self.models = models  # None when the page can't change the model
        self.log = ServerLog(services.trace_root) if first is None else first.log
        self.cookie_key = derive_key(services.master_key, "redoubt/cookie/v1")
        self.csrf_key = derive_key(services.master_key, "redoubt/csrf/v1")
        self.first_list = Background()
        self.adding = OneFile()
        # One at a time, for all apps: there is one model. The last of `looks` is being looked into
        # now. The key is the app, the member and what they picked.
        self.looking = OneModel() if first is None else first.looking
        self.looks: dict[tuple[str, UUID, str], Looked] = {} if first is None else first.looks
        # The conversation that each member has open, which is one for all apps.
        self.chats: dict[UUID, Talk] = {} if first is None else first.chats

    def is_elsewhere(self, app: str) -> bool:
        """Does another app here have this name? A question put to it is opened there. One of an
        app that is gone belongs to nobody here, and is shown everywhere."""
        return app != self.services.app and any(app == one.app for one in self.beside)

    def local_now(self) -> ModelProvider | None:
        """What a run asks from its start to its end, also if the model is changed meanwhile."""
        if self.models is not None:
            return self.models.now()
        return cast(ModelProvider | None, self.services.local)

    def to_look(self) -> ModelProvider | None:
        """What an inquiry asks. None if there is no model. One that is chosen and does not work is
        still passed on, and fails with the reason, so that the answer and the trace say it."""
        model, why = self.local_now(), self.services.no_model()
        if model is None or why == NOT_DOWNLOADED:
            return None
        return model if why is None else Unreachable(model, why)

    @contextmanager
    def database(self) -> Generator[Connection]:
        try:
            conn = self.services.settings.connect(APP_ROLE, autocommit=True)
        except psycopg.OperationalError as error:
            raise NoDatabase from error  # nothing was done yet, unlike an error further on
        with conn:
            yield conn

    # --- who is asking ---

    def session_of(self, request: Request) -> tuple[str | None, Session | None]:
        """The first cookie that we signed, whatever else came with it."""
        for cookie in read_cookies(request.headers.get("cookie", "")):
            session = read_session(self.cookie_key, cookie)
            if session is not None:
                return cookie, session
        return None, None

    def member_of(self, conn: Connection, request: Request) -> Member:
        """The member this browser chose, with the role the database gives them now."""
        _, session = self.session_of(request)
        if session is not None and session.member is not None:
            for member in list_members(conn):
                if member.id == session.member:
                    return member
        raise HTTPException(401, "choose who you are first")

    def owner_of(self, conn: Connection, request: Request, action: str) -> Member:
        member = self.member_of(conn, request)
        if member.role != "owner":
            raise HTTPException(403, f"only an owner may {action}")
        return member

    def caller_of(self, conn: Connection, member: Member) -> Caller:
        """This member in their open session, for a run."""
        try:
            return identify(conn, member, "web")
        except SessionError as error:
            raise HTTPException(503, str(error)) from None

    def set_cookie(self, response: Response, value: str) -> None:
        # Not `secure`: that needs https, and this never leaves the machine.
        response.set_cookie(
            COOKIE, value, max_age=LIFETIME, httponly=True, samesite="strict", path="/"
        )

    # --- what the app says about itself ---

    def on_purpose(self, text: str, caller: Caller) -> OnPurpose | None:
        """The answer, if it asks what the app can do or meets a limit. Asked before anything else
        gets the question."""
        here = self.services
        return ask_purpose(text, here.purpose, here.app, here.trace_root, caller=caller)

    # --- a question for the agent ---

    def inquiry_in(self, text: str) -> dict[str, str] | None:
        """The question that the agent could look into, if that is what was typed."""
        inquirer = self.surface.inquirer
        pick = None if inquirer is None else inquirer.hears(text)
        label = None if inquirer is None or pick is None else inquirer.asks(pick)
        return None if pick is None or label is None else {"pick": pick, "label": label}


async def _server_of(request: Request) -> Server:
    # `async`, so that it needs no worker thread. It waits for nothing.
    servers = cast(Sequence[Server], request.app.state.servers)
    named = request.scope.get(APP)
    return next((one for one in servers if one.services.app == named), servers[0])


# What an endpoint asks for to get the server.
Here = Annotated[Server, Depends(_server_of)]
