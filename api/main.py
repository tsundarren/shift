import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import engine
from .errors import Conflict, Invalid, NotFound
from .limits import Busy, RateLimited
from .models import Base
from .routes import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # fine for now; use migrations before changing existing tables
    yield


app = FastAPI(title="Shift", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def read_only_guard(request: Request, call_next):
    """In demo mode, refuse every write at the door, so a route added later can't forget to check."""
    if config.read_only() and request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
        return JSONResponse(status_code=403, content={"detail": "This demo is read-only."})
    return await call_next(request)


app.include_router(router)


def _error(status: int, headers: dict | None = None):
    async def handler(_: Request, exc: Exception):
        return JSONResponse(status_code=status, content={"detail": str(exc)}, headers=headers)
    return handler


app.add_exception_handler(NotFound, _error(404))
app.add_exception_handler(Invalid, _error(422))
app.add_exception_handler(Conflict, _error(409))
app.add_exception_handler(RateLimited, _error(429, {"Retry-After": "30"}))
app.add_exception_handler(Busy, _error(503, {"Retry-After": "5"}))


@app.get("/healthz")
def healthz():
    """Liveness only; deliberately doesn't touch the database, so a platform health check can't keep it awake."""
    return {"status": "ok"}


# Must stay LAST: the production image serves the built dashboard from "/" and this catches any path not matched above.
_static = Path(os.getenv("STATIC_DIR", "static"))
if _static.is_dir():
    app.mount("/", StaticFiles(directory=_static, html=True), name="dashboard")
