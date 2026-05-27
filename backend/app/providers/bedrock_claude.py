from __future__ import annotations

import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, ProfileNotFound

from app.config import Settings
from app.providers.base import EvalProviderBase, PageImage
from app.services.evaluator import EVAL_SYSTEM
from app.utils.aws import aws_credentials_available

logger = logging.getLogger(__name__)

OCR_PROMPT = (
    "Extract all text from this resume/CV image. Preserve structure and details. "
    "Output plain text only."
)


def _mime_to_bedrock_format(mime_type: str) -> str:
    m = (mime_type or "image/png").lower().split(";")[0].strip()
    mapping = {
        "image/png": "png",
        "image/jpeg": "jpeg",
        "image/jpg": "jpeg",
        "image/gif": "gif",
        "image/webp": "webp",
    }
    return mapping.get(m, "png")


def _image_part(image_bytes: bytes, mime_type: str) -> dict:
    fmt = _mime_to_bedrock_format(mime_type)
    return {"image": {"format": fmt, "source": {"bytes": image_bytes}}}


def _text_part(text: str) -> dict:
    return {"text": text}


def _model_disallows_temperature(model_id: str) -> bool:
    mid = model_id.lower()
    return "claude-opus-4-7" in mid or "claude-opus-5" in mid


def _bedrock_auth_error_message(settings: Settings, exc: Exception) -> str:
    _, detail = aws_credentials_available(settings)
    if detail:
        return detail
    return (
        f"AWS Bedrock authentication failed: {exc}. "
        "Check AWS_REGION, AWS_PROFILE, and credentials (`aws sts get-caller-identity`)."
    )


class BedrockClaudeProvider(EvalProviderBase):
    def __init__(
        self,
        *,
        settings: Settings,
        timeout_seconds: int,
        model_id: str | None = None,
    ) -> None:
        resolved = model_id or settings.bedrock_claude_model_id
        if not resolved:
            raise ValueError("BEDROCK_CLAUDE_MODEL_ID is not set.")
        if not settings.aws_region:
            raise ValueError("AWS_REGION is not set for Bedrock.")
        ok, msg = aws_credentials_available(settings)
        if not ok:
            raise RuntimeError(msg or "AWS credentials are not configured for Bedrock.")
        self._settings = settings
        self._model_id = resolved
        self.timeout_seconds = timeout_seconds
        cfg = Config(
            read_timeout=timeout_seconds,
            connect_timeout=min(30, timeout_seconds),
            retries={"max_attempts": 3, "mode": "adaptive"},
        )
        session_kw: dict = {"region_name": settings.aws_region}
        if settings.aws_profile:
            session_kw["profile_name"] = settings.aws_profile
        session = boto3.Session(**session_kw)
        self._client = session.client("bedrock-runtime", config=cfg)

    def _converse(self, messages: list[dict], system: str | None = None) -> str:
        inference_config: dict = {"maxTokens": 8192}
        if not _model_disallows_temperature(self._model_id):
            inference_config["temperature"] = 0.2
        kw: dict = {
            "modelId": self._model_id,
            "messages": messages,
            "inferenceConfig": inference_config,
        }
        if system:
            kw["system"] = [{"text": system}]
        try:
            resp = self._client.converse(**kw)
        except (NoCredentialsError, ProfileNotFound) as exc:
            raise RuntimeError(_bedrock_auth_error_message(self._settings, exc)) from exc
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"UnrecognizedClientException", "InvalidClientTokenId", "ExpiredTokenException"}:
                raise RuntimeError(_bedrock_auth_error_message(self._settings, exc)) from exc
            raise
        except BotoCoreError as exc:
            raise RuntimeError(f"AWS Bedrock request failed: {exc}") from exc

        out = (resp.get("output") or {}).get("message") or {}
        parts = out.get("content") or []
        texts = [p["text"] for p in parts if isinstance(p, dict) and "text" in p]
        if not texts:
            raise RuntimeError("Bedrock Claude returned empty response.")
        return "\n".join(texts).strip()

    def extract_text_from_image(self, *, image_bytes: bytes, mime_type: str) -> str:
        messages = [
            {
                "role": "user",
                "content": [_text_part(OCR_PROMPT), _image_part(image_bytes, mime_type)],
            }
        ]
        return self._converse(messages)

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
        content: list[dict] = [_text_part(user_prompt)]
        if page_images:
            content.append(_text_part("Reference CV page images:"))
            for img in page_images[:5]:
                content.append(_image_part(img.image_bytes, img.mime_type))
        messages = [{"role": "user", "content": content}]
        return self._converse(messages, system=EVAL_SYSTEM)
