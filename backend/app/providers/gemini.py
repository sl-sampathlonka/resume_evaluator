from __future__ import annotations

import logging

from google import genai
from google.genai import types

from app.config import Settings
from app.providers.base import EvalProviderBase, PageImage

logger = logging.getLogger(__name__)

OCR_PROMPT = (
    "Extract all text from this resume/CV image. Preserve structure, headings, "
    "bullet points, dates, and contact details. Output plain text only."
)

from app.services.evaluator import EVAL_SYSTEM


class GeminiProvider(EvalProviderBase):
    def __init__(
        self,
        *,
        settings: Settings,
        timeout_seconds: int,
        model_id: str | None = None,
    ) -> None:
        if settings.gemini_use_vertexai:
            if settings.google_api_key:
                self._client = genai.Client(vertexai=True, api_key=settings.google_api_key)
            elif settings.google_cloud_project and settings.google_cloud_location:
                self._client = genai.Client(
                    vertexai=True,
                    project=settings.google_cloud_project,
                    location=settings.google_cloud_location,
                )
            else:
                raise RuntimeError("Gemini Vertex AI auth not configured.")
        elif settings.google_api_key:
            self._client = genai.Client(api_key=settings.google_api_key)
        else:
            self._client = genai.Client()
        self._model_name = model_id or settings.gemini_model
        self.timeout_seconds = timeout_seconds

    def extract_text_from_image(self, *, image_bytes: bytes, mime_type: str) -> str:
        contents = [
            OCR_PROMPT,
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        ]
        response = self._client.models.generate_content(
            model=self._model_name,
            contents=contents,
        )
        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise RuntimeError("Gemini OCR returned empty text.")
        return text.strip()

    def evaluate_cv(
        self,
        *,
        cv_text: str,
        jd_text: str,
        custom_instructions: str | None,
        page_images: list[PageImage] | None = None,
    ) -> str:
        from app.services.evaluator import build_evaluation_prompt

        user_prompt = build_evaluation_prompt(cv_text, jd_text, custom_instructions)
        contents: list[object] = [user_prompt]
        if page_images:
            contents.append("Reference CV page images (if text extraction missed details):")
            for img in page_images[:5]:
                contents.append(types.Part.from_bytes(data=img.image_bytes, mime_type=img.mime_type))

        config = types.GenerateContentConfig(
            system_instruction=EVAL_SYSTEM,
            response_mime_type="application/json",
        )
        response = self._client.models.generate_content(
            model=self._model_name,
            contents=contents,
            config=config,
        )
        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise RuntimeError("Gemini evaluation returned empty response.")
        return text.strip()
