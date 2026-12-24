from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.routing import Route

from cepi_api import (
    auth,
    connected_apps,
    groceries,
    grocery_needs,
    households,
    invites,
    mcp_server,
    preferences,
    public,
    recipes,
    sharing,
)
from cepi_api.config import get_settings
from cepi_api.db import get_session
from cepi_api.generation import GenerationRefused, PhotoGenerationOff, PhotoQuotaUsedUp
from cepi_api.groceries import GroceriesError
from cepi_api.households import HouseholdError
from cepi_api.photos import PhotoError, PhotosBusy
from cepi_api.saving import RecipeNotFound


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.mcp = mcp_server.create_mcp_app(get_settings())
    async with app.state.mcp.router.lifespan_context(app.state.mcp):
        yield


sharing.keep_tokens_out_of_logs()

app = FastAPI(title="CEPI API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(recipes.router)
app.include_router(sharing.router)
app.include_router(public.router)
app.include_router(households.router)
app.include_router(invites.router)
app.include_router(groceries.router)
app.include_router(grocery_needs.router)
app.include_router(preferences.router)
app.include_router(connected_apps.router)
for path in mcp_server.PATHS:
    app.router.routes.append(Route(path, mcp_server.McpEndpoint()))


@app.exception_handler(RecipeNotFound)
def not_found(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Not found"}, status.HTTP_404_NOT_FOUND)


@app.exception_handler(HouseholdError)
@app.exception_handler(GroceriesError)
@app.exception_handler(PhotoError)
def refused(_request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)


@app.exception_handler(PhotosBusy)
def photos_busy(_request: Request, error: PhotosBusy) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status.HTTP_503_SERVICE_UNAVAILABLE)


@app.exception_handler(GenerationRefused)
def generation_refused(_request: Request, error: GenerationRefused) -> JSONResponse:
    code = status.HTTP_409_CONFLICT
    if isinstance(error, PhotoQuotaUsedUp):
        code = status.HTTP_429_TOO_MANY_REQUESTS
    elif isinstance(error, PhotoGenerationOff):
        code = status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse({"detail": str(error)}, code)


@app.get("/api/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    """Liveness plus a round trip to the database."""
    session.execute(text("SELECT 1"))
    return {"status": "ok", "env": get_settings().cepi_env, "database": "ok"}
