from .base import SendResult, SmsBackend

# Tests read this. Cleared by the test's own setUp, not automatically.
outbox = []


class LocMemBackend(SmsBackend):
    """Collects messages in memory so tests can assert on what was sent."""

    def send(self, phone, body):
        outbox.append({"phone": phone, "body": body})
        return SendResult(True, provider_id=f"locmem-{len(outbox)}")
