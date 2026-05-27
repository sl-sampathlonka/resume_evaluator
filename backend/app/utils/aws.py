from __future__ import annotations

import boto3

from app.config import Settings


def aws_credentials_available(settings: Settings) -> tuple[bool, str | None]:
    """Return whether boto3 can resolve AWS credentials for Bedrock."""
    if not settings.aws_region:
        return False, "Set AWS_REGION"
    session_kw: dict = {"region_name": settings.aws_region}
    if settings.aws_profile:
        session_kw["profile_name"] = settings.aws_profile
    try:
        session = boto3.Session(**session_kw)
        creds = session.get_credentials()
    except Exception as exc:
        return False, f"AWS credential check failed: {exc}"
    if creds is None:
        profile_hint = f" (profile: {settings.aws_profile})" if settings.aws_profile else ""
        return (
            False,
            "AWS credentials not found"
            f"{profile_hint}. Run `aws configure`, set AWS_PROFILE in .env, "
            "or export AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY.",
        )
    frozen = creds.get_frozen_credentials()
    if not frozen.access_key:
        return False, "AWS credentials resolved but access key is empty."
    return True, None
