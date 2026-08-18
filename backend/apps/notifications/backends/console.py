import logging

from .base import SendResult, SmsBackend

logger = logging.getLogger("booksal.sms")


class ConsoleBackend(SmsBackend):
    """Development default. Logs instead of sending, so nobody is texted by a
    test run or a local experiment."""

    def send(self, phone, body):
        logger.info("SMS to %s: %s", phone, body)
        return SendResult(True, provider_id="console")
