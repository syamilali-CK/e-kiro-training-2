"""FastAPI application entry point."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import register_error_handlers
from app.logging_utils import install_log_filter
from app.routers import auth as auth_router
from app.routers import cases as cases_router
from app.routers import documents as documents_router

settings = get_settings()

install_log_filter()

app = FastAPI(title="e-Faraid API")
register_error_handlers(app)
app.include_router(auth_router.router)
app.include_router(cases_router.router)
app.include_router(documents_router.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ok"}
