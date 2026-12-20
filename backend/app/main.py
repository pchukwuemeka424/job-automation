"""CareerOS Autopilot FastAPI application."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.config import get_settings
from app.core.exceptions import CareerOSError, to_http_exception
from app.core.rate_limit import RateLimitMiddleware
from app.database import close_db, connect_db

logging.basicConfig(level=logging.INFO)
# httpx logs full request URLs, which include the Telegram bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("careeros")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await connect_db()
    logger.info("Connected to MongoDB database=%s", settings.mongodb_database)
    from app.core.deps import get_or_create_default_user

    user = await get_or_create_default_user()
    logger.info("Local workspace user ready id=%s", user.id)
    yield
    await close_db()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            settings.frontend_url,
            "http://localhost:3000",
            "http://localhost:3001",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RateLimitMiddleware)

    @app.exception_handler(CareerOSError)
    async def careeros_error_handler(_: Request, exc: CareerOSError):
        http_exc = to_http_exception(exc)
        return JSONResponse(status_code=http_exc.status_code, content=http_exc.detail)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "careeros-api"}

    app.include_router(api_router)
    return app


app = create_app()
