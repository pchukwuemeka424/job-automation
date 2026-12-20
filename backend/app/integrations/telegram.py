"""Telegram Bot API helper for CareerOS notifications."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.config import get_settings
from app.core.security import decrypt_credential, encrypt_credential
from app.models.ai_usage import TelegramIntegration


class TelegramService:
    API = "https://api.telegram.org"

    @property
    def configured(self) -> bool:
        return bool(get_settings().telegram_bot_token)

    @property
    def bot_username(self) -> str:
        return (get_settings().telegram_bot_username or "").lstrip("@")

    def _resolve_token(self, integ: Optional[TelegramIntegration] = None) -> str:
        if integ and integ.bot_token_encrypted:
            try:
                token = decrypt_credential(integ.bot_token_encrypted)
                if token:
                    return token
            except Exception:
                pass
        return get_settings().telegram_bot_token or ""

    def _url(self, method: str, token: str) -> str:
        return f"{self.API}/bot{token}/{method}"

    async def verify_token(self, bot_token: str) -> str:
        """Validate a Telegram bot token via getMe and return the bot username."""
        token = bot_token.strip()
        if not token:
            raise ValueError("Bot token cannot be empty")
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.get(self._url("getMe", token))
            try:
                data = res.json()
            except Exception as exc:
                raise RuntimeError("Invalid response from Telegram API") from exc
            if res.status_code >= 400 or not data.get("ok"):
                description = data.get("description") or "Invalid Telegram bot token"
                raise RuntimeError(description)
            return (data.get("result", {}).get("username") or "").lstrip("@")

    async def send_message(
        self,
        chat_id: str,
        text: str,
        bot_token: Optional[str] = None,
        reply_markup: Optional[dict[str, Any]] = None,
        parse_mode: Optional[str] = None,
    ) -> dict[str, Any]:
        token = (bot_token or get_settings().telegram_bot_token or "").strip()
        if not token:
            raise RuntimeError("Telegram bot token is not configured")
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        if parse_mode:
            payload["parse_mode"] = parse_mode
        async with httpx.AsyncClient(timeout=20) as client:
            res = await client.post(
                self._url("sendMessage", token),
                json=payload,
            )
            data = res.json()
            if res.status_code >= 400 or not data.get("ok"):
                description = data.get("description") or res.text
                raise RuntimeError(self._friendly_error(description))
            return data

    async def answer_callback_query(
        self,
        callback_query_id: str,
        text: str = "",
        bot_token: Optional[str] = None,
    ) -> None:
        token = (bot_token or get_settings().telegram_bot_token or "").strip()
        if not token:
            return
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(
                self._url("answerCallbackQuery", token),
                json={"callback_query_id": callback_query_id, "text": text[:200]},
            )

    async def edit_message_text(
        self,
        chat_id: str,
        message_id: int,
        text: str,
        bot_token: Optional[str] = None,
        reply_markup: Optional[dict[str, Any]] = None,
    ) -> None:
        token = (bot_token or get_settings().telegram_bot_token or "").strip()
        if not token:
            return
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(self._url("editMessageText", token), json=payload)

    @staticmethod
    def _friendly_error(description: str) -> str:
        lower = description.lower()
        if "chat not found" in lower:
            return (
                "Chat not found. Open your bot in Telegram, press Start, "
                "then click Detect Chat ID."
            )
        if "bot can't initiate" in lower or "forbidden" in lower or "blocked" in lower:
            return (
                "The bot can't message you yet. Open your bot in Telegram and press Start "
                "(or unblock it), then try again."
            )
        return description

    async def detect_chats(self, bot_token: str) -> list[dict[str, str]]:
        """Return chats that have recently messaged the bot."""
        token = bot_token.strip()
        if not token:
            raise RuntimeError("Telegram bot token is not configured")
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.get(self._url("getUpdates", token))
            data = res.json()
        if res.status_code >= 400 or not data.get("ok"):
            raise RuntimeError(data.get("description") or "Could not read bot updates")
        chats: dict[str, dict[str, str]] = {}
        for update in data.get("result", []):
            msg = (
                update.get("message")
                or update.get("edited_message")
                or update.get("my_chat_member")
                or update.get("channel_post")
                or {}
            )
            chat = msg.get("chat") or {}
            if "id" not in chat:
                continue
            chat_id = str(chat["id"])
            chats[chat_id] = {
                "chat_id": chat_id,
                "username": chat.get("username") or "",
                "name": " ".join(
                    p for p in [chat.get("first_name"), chat.get("last_name")] if p
                )
                or chat.get("title")
                or "",
                "type": chat.get("type") or "",
            }
        return list(chats.values())

    async def connect(
        self,
        user_id: str,
        chat_id: str,
        username: str = "",
        bot_token: str = "",
    ) -> TelegramIntegration:
        chat_id = chat_id.strip()
        bot_token = bot_token.strip()
        if not chat_id:
            raise ValueError("Chat ID is required")

        integ = await TelegramIntegration.find_one(TelegramIntegration.user_id == user_id)
        if integ is None:
            integ = TelegramIntegration(user_id=user_id)

        if bot_token:
            detected_username = await self.verify_token(bot_token)
            integ.bot_token_encrypted = encrypt_credential(bot_token)
            integ.bot_username = detected_username

        active_token = bot_token or self._resolve_token(integ)

        integ.chat_id = chat_id
        integ.username = username.strip().lstrip("@")
        integ.connected = True
        integ.updated_at = datetime.now(timezone.utc)

        # Verify destination when a bot token is available
        if active_token:
            await self.send_message(
                chat_id,
                "CareerOS Autopilot is connected.\n"
                "You will receive alerts for interviews, review queue items, and submission updates.",
                bot_token=active_token,
            )
            integ.last_notified_at = datetime.now(timezone.utc)

        await integ.save()
        return integ

    async def disconnect(self, user_id: str) -> None:
        integ = await TelegramIntegration.find_one(TelegramIntegration.user_id == user_id)
        if not integ:
            return
        integ.connected = False
        integ.chat_id = ""
        integ.username = ""
        integ.bot_token_encrypted = ""
        integ.bot_username = ""
        integ.updated_at = datetime.now(timezone.utc)
        await integ.save()

    async def send_test(self, user_id: str) -> None:
        integ = await TelegramIntegration.find_one(
            TelegramIntegration.user_id == user_id,
            TelegramIntegration.connected == True,  # noqa: E712
        )
        if not integ or not integ.chat_id:
            raise RuntimeError("Telegram is not connected")
        token = self._resolve_token(integ)
        if not token:
            raise RuntimeError("Telegram bot token is not configured")
        await self.send_message(
            integ.chat_id,
            "CareerOS test notification — your Telegram alerts are working.",
            bot_token=token,
        )
        integ.last_notified_at = datetime.now(timezone.utc)
        integ.updated_at = datetime.now(timezone.utc)
        await integ.save()

    async def send_application_approval_request(
        self,
        user_id: str,
        application: Any,
        job: Any = None,
        match: Any = None,
    ) -> bool:
        """Send an interactive Approve & Apply / Reject card to the user's Telegram chat."""
        integ = await TelegramIntegration.find_one(
            TelegramIntegration.user_id == user_id,
            TelegramIntegration.connected == True,  # noqa: E712
        )
        if not integ or not integ.chat_id:
            return False
        token = self._resolve_token(integ)
        if not token:
            return False

        lines = [
            "New Job Ready for Your Approval",
            f"Role: {application.job_title}",
            f"Company: {application.employer_name}",
        ]
        if match is not None and getattr(match, "match_score", None) is not None:
            lines.append(f"Match score: {int(round(match.match_score))}%")
        docs_status = []
        if application.tailored_cv_document_id:
            docs_status.append("Tailored CV")
        if application.cover_letter_document_id:
            docs_status.append("Cover Letter")
        if docs_status:
            lines.append(f"Prepared: {' + '.join(docs_status)}")

        auto_ans = getattr(application, "auto_answered_sensitive", None) or {}
        if auto_ans:
            lines.append("Auto-answered sensitive questions:")
            for q, a in list(auto_ans.items())[:5]:
                short_q = q if len(q) <= 60 else q[:57] + "..."
                lines.append(f"  - {short_q}: {a}")

        pending = getattr(application, "sensitive_questions_pending", None) or []
        if pending:
            lines.append(
                f"Pending human review ({len(pending)}): "
                + ", ".join(p[:40] for p in pending[:3])
            )

        url = application.application_url or (getattr(job, "application_url", "") if job else "")
        if url:
            lines.append(f"Link: {url}")

        app_id = str(application.id)
        reply_markup = {
            "inline_keyboard": [
                [
                    {"text": "Approve & Apply", "callback_data": f"approve:{app_id}"},
                    {"text": "Reject", "callback_data": f"reject:{app_id}"},
                ]
            ]
        }

        res = await self.send_message(
            integ.chat_id,
            "\n".join(lines),
            bot_token=token,
            reply_markup=reply_markup,
        )
        msg_id = (res.get("result") or {}).get("message_id")
        now = datetime.now(timezone.utc)
        application.telegram_approval_sent_at = now
        if msg_id is not None:
            application.telegram_message_id = int(msg_id)
        application.updated_at = now
        await application.save()

        integ.last_notified_at = now
        integ.updated_at = now
        await integ.save()
        return True

    async def send_submission_result(self, user_id: str, application: Any) -> bool:
        """Notify the user in Telegram after an approved application is submitted."""
        integ = await TelegramIntegration.find_one(
            TelegramIntegration.user_id == user_id,
            TelegramIntegration.connected == True,  # noqa: E712
        )
        if not integ or not integ.chat_id:
            return False
        token = self._resolve_token(integ)
        if not token:
            return False

        status_val = getattr(application.status, "value", str(application.status))
        lines = [
            f"Application Update: {application.job_title} at {application.employer_name}",
            f"Status: {status_val}",
        ]
        if application.submission_confirmation:
            lines.append(f"Confirmation: {application.submission_confirmation}")
        if application.intervention_reason:
            lines.append(f"Note: {application.intervention_reason}")
        if application.error_message:
            lines.append(f"Error: {application.error_message}")
        if application.requires_external_completion and application.application_url:
            lines.append(f"Complete externally: {application.application_url}")

        await self.send_message(integ.chat_id, "\n".join(lines), bot_token=token)
        integ.last_notified_at = datetime.now(timezone.utc)
        integ.updated_at = datetime.now(timezone.utc)
        await integ.save()
        return True

    async def handle_update(
        self, integ: TelegramIntegration, update: dict[str, Any]
    ) -> bool:
        """Process a single Telegram update (approve/reject callback_query)."""
        cb = update.get("callback_query")
        if not cb:
            return False

        token = self._resolve_token(integ)
        cb_id = cb.get("id", "")
        data = str(cb.get("data") or "")
        msg = cb.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id") or "")
        message_id = msg.get("message_id")

        if integ.chat_id and chat_id and chat_id != str(integ.chat_id):
            await self.answer_callback_query(cb_id, "Unauthorized chat", bot_token=token)
            return False

        if ":" not in data:
            return False
        action, app_id = data.split(":", 1)
        if action not in ("approve", "reject") or not app_id:
            return False

        from app.models.application import Application, ApplicationEvent
        from app.models.enums import ApplicationStatus
        from app.models.job import JobMatch

        app = await Application.get(app_id)
        if app is None or app.user_id != integ.user_id:
            await self.answer_callback_query(cb_id, "Application not found", bot_token=token)
            return False

        now = datetime.now(timezone.utc)
        if action == "approve":
            if app.status == ApplicationStatus.SUBMITTED:
                await self.answer_callback_query(cb_id, "Already submitted", bot_token=token)
                return True

            app.approved_at = now
            if not app.sensitive_questions_pending:
                app.status = ApplicationStatus.READY_FOR_REVIEW
                app.intervention_reason = ""
            app.updated_at = now
            await app.save()
            await ApplicationEvent(
                application_id=str(app.id),
                user_id=integ.user_id,
                event_type="approved",
                description="Approved via Telegram bot",
            ).insert()

            await self.answer_callback_query(
                cb_id, "Approved! Submitting application...", bot_token=token
            )
            if message_id is not None:
                await self.edit_message_text(
                    chat_id,
                    int(message_id),
                    f"Approved via Telegram: {app.job_title} at {app.employer_name}\n"
                    "Submitting application now...",
                    bot_token=token,
                )

            from app.workers.tasks import submit_approved_application

            submit_approved_application.delay(str(app.id))
            return True

        # action == "reject"
        app.status = ApplicationStatus.REJECTED
        app.updated_at = now
        await app.save()
        if app.match_id:
            match = await JobMatch.get(app.match_id)
            if match:
                match.user_rejected = True
                await match.save()
        await ApplicationEvent(
            application_id=str(app.id),
            user_id=integ.user_id,
            event_type="rejected",
            description="Rejected via Telegram bot",
        ).insert()

        await self.answer_callback_query(cb_id, "Application rejected", bot_token=token)
        if message_id is not None:
            await self.edit_message_text(
                chat_id,
                int(message_id),
                f"Rejected via Telegram: {app.job_title} at {app.employer_name}",
                bot_token=token,
            )
        return True

    async def poll_updates(self, integ: TelegramIntegration) -> int:
        """Poll Telegram getUpdates for a connected integration and handle callbacks."""
        token = self._resolve_token(integ)
        if not token or not integ.connected:
            return 0
        params: dict[str, Any] = {
            "timeout": 0,
            "allowed_updates": ["callback_query"],
        }
        if integ.last_update_id:
            params["offset"] = integ.last_update_id + 1

        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(self._url("getUpdates", token), json=params)
            data = res.json()
        if res.status_code >= 400 or not data.get("ok"):
            return 0

        handled = 0
        max_id = integ.last_update_id or 0
        for update in data.get("result", []):
            uid = int(update.get("update_id", 0))
            if uid > max_id:
                max_id = uid
            if await self.handle_update(integ, update):
                handled += 1

        if max_id > (integ.last_update_id or 0):
            integ.last_update_id = max_id
            integ.updated_at = datetime.now(timezone.utc)
            await integ.save()
        return handled


telegram_service = TelegramService()
