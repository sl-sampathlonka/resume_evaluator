from unittest.mock import MagicMock, patch

from app.config import Settings
from app.utils.aws import aws_credentials_available


def test_aws_credentials_missing_when_no_creds():
    settings = Settings(aws_region="us-west-2", aws_profile=None)
    with patch("app.utils.aws.boto3.Session") as session_cls:
        session = MagicMock()
        session.get_credentials.return_value = None
        session_cls.return_value = session
        ok, msg = aws_credentials_available(settings)
    assert ok is False
    assert msg is not None
    assert "credentials not found" in msg.lower()


def test_aws_credentials_ok_when_present():
    settings = Settings(aws_region="us-west-2")
    creds = MagicMock()
    creds.get_frozen_credentials.return_value = MagicMock(access_key="AKIATEST")
    with patch("app.utils.aws.boto3.Session") as session_cls:
        session = MagicMock()
        session.get_credentials.return_value = creds
        session_cls.return_value = session
        ok, msg = aws_credentials_available(settings)
    assert ok is True
    assert msg is None
