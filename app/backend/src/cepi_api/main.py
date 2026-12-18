from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from cepi_api.config import get_settings
from cepi_api.db import get_session

app = FastAPI(title="CEPI API")


@app.get("/api/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    """Liveness plus a round trip to the database."""
    session.execute(text("SELECT 1"))
    return {"status": "ok", "env": get_settings().cepi_env, "database": "ok"}
