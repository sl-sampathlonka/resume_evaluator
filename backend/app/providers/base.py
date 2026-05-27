from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.config import Settings


@dataclass(frozen=True)
class PageImage:
    image_bytes: bytes
    mime_type: str


class EvalProviderBase(ABC):
    timeout_seconds: int

    @abstractmethod
    def extract_text_from_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    def evaluate_cv(
        self,
        *,
        cv_text: str,
        jd_text: str,
        custom_instructions: str | None,
        page_images: list[PageImage] | None = None,
    ) -> str:
        """Return raw JSON string from the model."""
        raise NotImplementedError


def get_provider(
    provider_name: str,
    *,
    settings: Settings,
    model_id: str | None = None,
) -> EvalProviderBase:
    from app.providers.bedrock_claude import BedrockClaudeProvider
    from app.providers.gemini import GeminiProvider
    from app.providers.vllm_openai import VllmOpenAIProvider
    from app.schemas import EvalProvider

    timeout = settings.eval_request_timeout_seconds
    parsed = EvalProvider(provider_name)

    if parsed == EvalProvider.gemini:
        return GeminiProvider(settings=settings, timeout_seconds=timeout, model_id=model_id)
    if parsed == EvalProvider.bedrock_claude:
        return BedrockClaudeProvider(settings=settings, timeout_seconds=timeout, model_id=model_id)
    return VllmOpenAIProvider(settings=settings, timeout_seconds=timeout, model_id=model_id)
