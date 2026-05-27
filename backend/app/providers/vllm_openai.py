from __future__ import annotations

import logging

import httpx

from app.config import Settings
from app.providers.base import EvalProviderBase, PageImage

logger = logging.getLogger(__name__)

OCR_PROMPT = (
    "Extract all text from this resume/CV image. Preserve structure and details. "
    "Output plain text only."
)

from app.services.evaluator import EVAL_SYSTEM


class VllmOpenAIProvider(EvalProviderBase):
    def __init__(
        self,
        *,
        settings: Settings,
        timeout_seconds: int,
        model_id: str | None = None,
    ) -> None:
        self._base_url = settings.vllm_base_url.rstrip("/")
        self._model = model_id or settings.vllm_model
        self._api_key = settings.vllm_api_key
        self._supports_vision = settings.vllm_supports_vision
        self.timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _chat(self, messages: list[dict]) -> str:
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": 0.2,
        }
        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.post(
                f"{self._base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("vLLM returned no choices.")
        content = choices[0].get("message", {}).get("content", "")
        if not content.strip():
            raise RuntimeError("vLLM returned empty content.")
        return content.strip()

    def extract_text_from_image(self, *, image_bytes: bytes, mime_type: str) -> str:
        if not self._supports_vision:
            raise RuntimeError(
                "vLLM model is text-only. Use Gemini or Claude for OCR, or set VLLM_SUPPORTS_VISION=true."
            )
        import base64

        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime_type};base64,{b64}"
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]
        return self._chat(messages)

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
        if self._supports_vision and page_images:
            import base64

            parts: list[dict] = [{"type": "text", "text": user_prompt}]
            for img in page_images[:5]:
                b64 = base64.b64encode(img.image_bytes).decode("ascii")
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{img.mime_type};base64,{b64}"},
                    }
                )
            messages = [
                {"role": "system", "content": EVAL_SYSTEM},
                {"role": "user", "content": parts},
            ]
        else:
            messages = [
                {"role": "system", "content": EVAL_SYSTEM},
                {"role": "user", "content": user_prompt},
            ]
        return self._chat(messages)
