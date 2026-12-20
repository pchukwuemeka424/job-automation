"""Integrations health, Gmail OAuth, and Telegram endpoints."""

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.deps import CurrentUser
from app.core.security import create_access_token, decode_token
from app.integrations.gmail import gmail_service
from app.integrations.telegram import telegram_service
from app.models.ai_usage import GmailIntegration, TelegramIntegration
from app.models.enums import JobProvider
from app.models.job import Job

router = APIRouter()


class TelegramConnectRequest(BaseModel):
    chat_id: str = Field(min_length=1, max_length=64)
    username: str = Field(default="", max_length=64)
    bot_token: str = Field(default="", max_length=256)


@router.get("")
async def list_integrations(user: CurrentUser):
    gmail = await GmailIntegration.find_one(GmailIntegration.user_id == str(user.id))
    telegram = await TelegramIntegration.find_one(
        TelegramIntegration.user_id == str(user.id)
    )
    settings = get_settings()
    adzuna_jobs = await Job.find(
        Job.provider == JobProvider.ADZUNA, Job.is_expired == False  # noqa: E712
    ).count()
    return {
        "email": {
            "provider": "gmail",
            "connected": bool(gmail and gmail.connected),
            "email_address": gmail.email_address if gmail else "",
        },
        "telegram": {
            "provider": "telegram",
            "connected": bool(telegram and telegram.connected),
            "chat_id": telegram.chat_id if telegram and telegram.connected else "",
            "username": telegram.username if telegram and telegram.connected else "",
            "bot_configured": bool(
                telegram_service.configured or (telegram and telegram.bot_token_encrypted)
            ),
            "bot_username": (
                telegram.bot_username
                if telegram and telegram.bot_username
                else (
                    settings.telegram_bot_username.lstrip("@")
                    if settings.telegram_bot_username
                    else ""
                )
            ),
        },
        "adzuna": {
            "provider": "adzuna",
            "configured": bool(settings.adzuna_app_id and settings.adzuna_app_key),
            "country": settings.adzuna_country,
            "active_jobs": adzuna_jobs,
        },
    }


@router.get("/health")
async def integrations_health(user: CurrentUser):
    settings = get_settings()
    telegram = await TelegramIntegration.find_one(
        TelegramIntegration.user_id == str(user.id)
    )
    return {
        "openrouter": bool(settings.openrouter_api_key),
        "mongodb": True,
        "redis": settings.redis_url,
        "r2": bool(settings.cloudflare_r2_access_key_id),
        "google_oauth": bool(settings.google_client_id and settings.google_client_secret),
        "telegram_bot": bool(
            settings.telegram_bot_token or (telegram and telegram.bot_token_encrypted)
        ),
        "adzuna": bool(settings.adzuna_app_id and settings.adzuna_app_key),
    }


@router.post("/email/connect")
async def connect_email(user: CurrentUser):
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(
            status_code=400,
            detail={"message": "Google OAuth not configured", "code": "integration_error"},
        )
    state = create_access_token(str(user.id), extra={"purpose": "gmail_oauth"})
    url = gmail_service.get_auth_url(state)
    return {"authorization_url": url}


@router.get("/email/callback")
async def email_callback(code: str = Query(...), state: str = Query(...)):
    payload = decode_token(state)
    if not payload or payload.get("purpose") != "gmail_oauth":
        raise HTTPException(status_code=400, detail={"message": "Invalid OAuth state"})
    user_id = payload["sub"]
    await gmail_service.exchange_code(code, user_id)
    settings = get_settings()
    return RedirectResponse(f"{settings.frontend_url}/integrations?email=connected")


@router.delete("/email/disconnect")
async def disconnect_email(user: CurrentUser):
    await gmail_service.disconnect(str(user.id))
    return {"message": "Gmail disconnected"}


@router.post("/telegram/connect")
async def connect_telegram(user: CurrentUser, body: TelegramConnectRequest):
    try:
        integ = await telegram_service.connect(
            str(user.id),
            chat_id=body.chat_id,
            username=body.username,
            bot_token=body.bot_token,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={"message": str(e), "code": "validation_error"},
        ) from e
    except RuntimeError as e:
        raise HTTPException(
            status_code=400,
            detail={"message": str(e), "code": "telegram_error"},
        ) from e

    return {
        "connected": integ.connected,
        "chat_id": integ.chat_id,
        "username": integ.username,
        "bot_configured": bool(
            telegram_service.configured or integ.bot_token_encrypted
        ),
        "bot_username": integ.bot_username or telegram_service.bot_username,
    }


class TelegramDetectRequest(BaseModel):
    bot_token: str = Field(default="", max_length=256)


@router.post("/telegram/detect")
async def detect_telegram_chat(user: CurrentUser, body: TelegramDetectRequest):
    integ = await TelegramIntegration.find_one(TelegramIntegration.user_id == str(user.id))
    token = body.bot_token.strip() or telegram_service._resolve_token(integ)
    try:
        bot_username = await telegram_service.verify_token(token) if token else ""
        chats = await telegram_service.detect_chats(token)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(
            status_code=400,
            detail={"message": str(e), "code": "telegram_error"},
        ) from e
    return {"bot_username": bot_username, "chats": chats}


@router.post("/telegram/test")
async def test_telegram(user: CurrentUser):
    try:
        await telegram_service.send_test(str(user.id))
    except RuntimeError as e:
        raise HTTPException(
            status_code=400,
            detail={"message": str(e), "code": "telegram_error"},
        ) from e
    return {"ok": True, "message": "Test notification sent"}


@router.delete("/telegram/disconnect")
async def disconnect_telegram(user: CurrentUser):
    await telegram_service.disconnect(str(user.id))
    return {"message": "Telegram disconnected"}


@router.post("/telegram/webhook")
async def telegram_webhook(update: dict):
    """Optional webhook endpoint for Telegram callback queries in production."""
    cb = update.get("callback_query") or {}
    chat_id = str(((cb.get("message") or {}).get("chat") or {}).get("id") or "")
    if not chat_id:
        return {"ok": True}
    integ = await TelegramIntegration.find_one(
        TelegramIntegration.chat_id == chat_id,
        TelegramIntegration.connected == True,  # noqa: E712
    )
    if integ:
        await telegram_service.handle_update(integ, update)
    return {"ok": True}
