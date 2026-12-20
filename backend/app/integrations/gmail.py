"""Gmail OAuth integration for response monitoring."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.core.security import decrypt_credential, encrypt_credential
from app.models.ai_usage import GmailIntegration

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
]


class GmailService:
    def get_auth_url(self, state: str) -> str:
        settings = get_settings()
        from urllib.parse import urlencode

        params = {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    async def exchange_code(self, code: str, user_id: str) -> GmailIntegration:
        settings = get_settings()
        import httpx

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if resp.status_code >= 400:
                raise ValueError(f"OAuth token exchange failed: {resp.text[:300]}")
            tokens = resp.json()

        email = await self._fetch_email(tokens["access_token"])
        integ = await GmailIntegration.find_one(GmailIntegration.user_id == user_id)
        if integ is None:
            integ = GmailIntegration(user_id=user_id)

        integ.encrypted_access_token = encrypt_credential(tokens["access_token"])
        if tokens.get("refresh_token"):
            integ.encrypted_refresh_token = encrypt_credential(tokens["refresh_token"])
        integ.email_address = email
        integ.scopes = SCOPES
        integ.connected = True
        integ.updated_at = datetime.now(timezone.utc)
        if integ.id:
            await integ.save()
        else:
            await integ.insert()
        return integ

    async def _fetch_email(self, access_token: str) -> str:
        import httpx

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code >= 400:
                return ""
            return resp.json().get("email", "")

    async def disconnect(self, user_id: str) -> None:
        integ = await GmailIntegration.find_one(GmailIntegration.user_id == user_id)
        if integ:
            integ.connected = False
            integ.encrypted_access_token = ""
            integ.encrypted_refresh_token = ""
            integ.updated_at = datetime.now(timezone.utc)
            await integ.save()

    async def poll_user_inbox(self, user_id: str) -> int:
        integ = await GmailIntegration.find_one(
            GmailIntegration.user_id == user_id,
            GmailIntegration.connected == True,  # noqa: E712
        )
        if not integ or not integ.encrypted_access_token:
            return 0

        try:
            access_token = decrypt_credential(integ.encrypted_access_token)
        except ValueError:
            return 0

        import httpx

        from app.agents.response_agent import response_agent

        query = (
            "newer_than:14d (application OR applied OR applying OR interview OR regret "
            "OR position OR vacancy OR hiring OR \"thank you for\")"
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Refresh if needed would go here
            list_resp = await client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"q": query, "maxResults": 25},
            )
            if list_resp.status_code == 401 and integ.encrypted_refresh_token:
                access_token = await self._refresh_token(integ)
                list_resp = await client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"q": query, "maxResults": 25},
                )
            if list_resp.status_code >= 400:
                logger.warning("Gmail list failed: %s", list_resp.text[:200])
                return 0

            messages = list_resp.json().get("messages") or []
            count = 0
            for msg in messages:
                detail = await client.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg['id']}",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
                )
                if detail.status_code >= 400:
                    continue
                data = detail.json()
                headers = {
                    h["name"].lower(): h["value"]
                    for h in (data.get("payload") or {}).get("headers") or []
                }
                await response_agent.classify_and_match(
                    user_id=user_id,
                    gmail_message_id=msg["id"],
                    subject=headers.get("subject", ""),
                    sender=headers.get("from", ""),
                    snippet=data.get("snippet", ""),
                    thread_id=data.get("threadId", ""),
                )
                count += 1
            return count

    async def _refresh_token(self, integ: GmailIntegration) -> str:
        settings = get_settings()
        import httpx

        refresh = decrypt_credential(integ.encrypted_refresh_token)
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh,
                    "grant_type": "refresh_token",
                },
            )
            resp.raise_for_status()
            tokens = resp.json()
            integ.encrypted_access_token = encrypt_credential(tokens["access_token"])
            integ.updated_at = datetime.now(timezone.utc)
            await integ.save()
            return tokens["access_token"]


gmail_service = GmailService()
