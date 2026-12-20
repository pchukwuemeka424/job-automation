"""Centralised OpenRouter LLM service with usage tracking and limits."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.models.ai_usage import AIUsage

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Approximate USD per 1M tokens (fallback estimates)
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "openai/gpt-4o-mini": (0.15, 0.60),
    "openai/gpt-4o": (2.50, 10.00),
    "anthropic/claude-3.5-sonnet": (3.00, 15.00),
    "google/gemini-flash-1.5": (0.075, 0.30),
}

_response_cache: dict[str, Any] = {}


class OpenRouterError(Exception):
    pass


class SpendLimitExceeded(OpenRouterError):
    pass


class OpenRouterService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.settings.frontend_url,
            "X-Title": "CareerOS Autopilot",
        }

    def select_model(self, task_type: str) -> str:
        mapping = {
            "extraction": self.settings.openrouter_extraction_model,
            "screening": self.settings.openrouter_default_model,
            "classification": self.settings.openrouter_default_model,
            "matching": self.settings.openrouter_matching_model,
            "cv_writing": self.settings.openrouter_writing_model,
            "cover_letter": self.settings.openrouter_writing_model,
            "application_answers": self.settings.openrouter_writing_model,
        }
        return mapping.get(task_type, self.settings.openrouter_default_model)

    def estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        inp, out = MODEL_PRICING.get(model, (1.0, 3.0))
        return (input_tokens * inp + output_tokens * out) / 1_000_000

    async def check_spend_limits(self, user_id: str) -> None:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        usages = await AIUsage.find(
            AIUsage.user_id == user_id,
            AIUsage.timestamp >= start,
        ).to_list()
        user_spend = sum(u.estimated_cost_usd for u in usages)
        if user_spend >= self.settings.openrouter_per_user_daily_limit_usd:
            raise SpendLimitExceeded(
                f"Daily AI spend limit reached (${user_spend:.4f})"
            )

    def _cache_key(self, model: str, messages: list[dict], schema_name: str) -> str:
        payload = json.dumps({"model": model, "messages": messages, "schema": schema_name}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
    async def _chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        response_format: dict[str, Any] | None = None,
        temperature: float = 0.2,
        timeout: float = 90.0,
    ) -> dict[str, Any]:
        if not self.settings.openrouter_api_key:
            raise OpenRouterError("OPENROUTER_API_KEY is not configured")

        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if response_format:
            body["response_format"] = response_format

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{self.settings.openrouter_base_url}/chat/completions",
                headers=self._headers(),
                json=body,
            )
            if resp.status_code == 429:
                raise OpenRouterError("OpenRouter rate limited")
            if resp.status_code >= 400:
                raise OpenRouterError(f"OpenRouter error {resp.status_code}: {resp.text[:500]}")
            return resp.json()

    async def complete(
        self,
        *,
        user_id: str,
        task_type: str,
        system_prompt: str,
        user_prompt: str,
        prompt_version: str = "v1",
        temperature: float = 0.2,
        use_cache: bool = True,
    ) -> str:
        await self.check_spend_limits(user_id)
        model = self.select_model(task_type)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        cache_key = self._cache_key(model, messages, "text")
        if use_cache and cache_key in _response_cache:
            return _response_cache[cache_key]

        try:
            data = await self._chat(model=model, messages=messages, temperature=temperature)
        except OpenRouterError:
            # Fallback to default model
            if model != self.settings.openrouter_default_model:
                logger.warning("Falling back to default model for %s", task_type)
                model = self.settings.openrouter_default_model
                data = await self._chat(model=model, messages=messages, temperature=temperature)
            else:
                raise

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        cost = self.estimate_cost(model, input_tokens, output_tokens)

        await AIUsage(
            user_id=user_id,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
            task_type=task_type,
            prompt_version=prompt_version,
        ).insert()

        if use_cache:
            _response_cache[cache_key] = content
        return content

    async def complete_structured(
        self,
        *,
        user_id: str,
        task_type: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        prompt_version: str = "v1",
        temperature: float = 0.1,
    ) -> T:
        """Request JSON matching a Pydantic model and validate the response."""
        await self.check_spend_limits(user_id)
        model = self.select_model(task_type)
        schema = response_model.model_json_schema()
        messages = [
            {
                "role": "system",
                "content": (
                    f"{system_prompt}\n\n"
                    "Respond ONLY with valid JSON matching this schema. "
                    "Do not invent facts not present in the source material.\n"
                    f"Schema: {json.dumps(schema)}"
                ),
            },
            {"role": "user", "content": user_prompt},
        ]
        cache_key = self._cache_key(model, messages, response_model.__name__)
        if cache_key in _response_cache:
            return response_model.model_validate(_response_cache[cache_key])

        data = await self._chat(
            model=model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=temperature,
        )
        raw = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        cost = self.estimate_cost(
            model,
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
        )
        await AIUsage(
            user_id=user_id,
            model=model,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            estimated_cost_usd=cost,
            task_type=task_type,
            prompt_version=prompt_version,
        ).insert()

        try:
            parsed = json.loads(raw)
            result = response_model.model_validate(parsed)
            _response_cache[cache_key] = parsed
            return result
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.error("Structured output validation failed: %s", exc)
            raise OpenRouterError(f"Invalid structured response: {exc}") from exc

    async def get_daily_spend(self, user_id: str) -> float:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        usages = await AIUsage.find(
            AIUsage.user_id == user_id,
            AIUsage.timestamp >= start,
        ).to_list()
        return sum(u.estimated_cost_usd for u in usages)


openrouter_service = OpenRouterService()
