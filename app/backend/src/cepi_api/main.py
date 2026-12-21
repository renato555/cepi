from typing import Annotated

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from cepi_api import auth, recipes
from cepi_api.config import get_settings
from cepi_api.db import get_session
from cepi_api.photos import PhotoError
from cepi_api.saving import RecipeNotFound

app = FastAPI(title="CEPI API")
app.include_router(auth.router)
app.include_router(recipes.router)


@app.exception_handler(RecipeNotFound)
def recipe_not_found(_request: Request, _error: RecipeNotFound) -> JSONResponse:
    return JSONResponse({"detail": "Not found"}, status.HTTP_404_NOT_FOUND)


@app.exception_handler(PhotoError)
def photo_refused(_request: Request, error: PhotoError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)


@app.get("/api/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    """Liveness plus a round trip to the database."""
    session.execute(text("SELECT 1"))
    return {"status": "ok", "env": get_settings().cepi_env, "database": "ok"}
