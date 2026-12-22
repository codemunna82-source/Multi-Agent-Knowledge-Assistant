import logging
from typing import Protocol

from app.core.config import get_settings

log = logging.getLogger("civic.sms")


class SmsSender(Protocol):
    async def send_otp(self, phone_e164: str, code: str) -> None: ...

    async def send_notice(self, phone_e164: str, text: str) -> None: ...


class ConsoleSmsSender:
    """Local development only. Logs the code; Settings.validate_for_runtime forbids it elsewhere."""

    async def send_otp(self, phone_e164: str, code: str) -> None:
        log.warning("DEV OTP for %s is %s", phone_e164, code)

    async def send_notice(self, phone_e164: str, text: str) -> None:
        log.warning("DEV SMS to %s: %s", phone_e164, text)


class SnsSmsSender:
    """Amazon SNS transactional SMS. India requires DLT-registered sender ID and template; configure in phase 12.
    Not exercised by tests (needs AWS)."""

    async def send_otp(self, phone_e164: str, code: str) -> None:  # pragma: no cover
        import asyncio

        import boto3

        client = boto3.client("sns")
        message = f"{code} is your Nagrik login code. It expires in {get_settings().otp_ttl_minutes} minutes. Do not share it."
        await asyncio.to_thread(
            client.publish,
            PhoneNumber=phone_e164,
            Message=message,
            MessageAttributes={"AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}},
        )

    async def send_notice(self, phone_e164: str, text: str) -> None:  # pragma: no cover
        import asyncio

        import boto3

        await asyncio.to_thread(
            boto3.client("sns").publish,
            PhoneNumber=phone_e164,
            Message=text,
            MessageAttributes={"AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}},
        )


_sender: SmsSender | None = None


def get_sms_sender() -> SmsSender:
    global _sender
    if _sender is None:
        _sender = SnsSmsSender() if get_settings().sms_backend == "sns" else ConsoleSmsSender()
    return _sender
